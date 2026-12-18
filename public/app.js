/* AgriScan Vercel Frontend Controller */

const STORAGE_KEY = "agriscan_history_v1";
const ALLOWED_EXTS = [".jpg", ".jpeg", ".png"];
const ALLOWED_MIMES = ["image/jpeg", "image/jpg", "image/png"];
const MAX_BYTES = 15 * 1024 * 1024;

let currentImageDataUrl = "";
let currentFilename = "label.png";
let lastAnalysisResult = null;
let webcamStream = null;

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function getHistory() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
  } catch {
    return [];
  }
}

function setHistory(items) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
  updateDashboardStats();
}

function switchPage(pageName) {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.page === pageName);
  });
  document.querySelectorAll(".page").forEach((sec) => {
    sec.classList.toggle("active", sec.id === `page-${pageName}`);
  });
  if (pageName === "history") {
    document.getElementById("history-detail-view").style.display = "none";
    document.getElementById("history-list").style.display = "block";
    renderHistoryList();
  }
  if (pageName === "dashboard") {
    renderDashboardRecent();
  }
}

async function checkApiHealth() {
  const statusEl = document.getElementById("service-status-box");
  const statAiEl = document.getElementById("stat-ai-mode");
  try {
    const res = await fetch("/api/health");
    if (!res.ok) throw new Error("Health check failed");
    const data = await res.json();
    if (data.ai_configured) {
      statusEl.innerHTML = `<strong>Service Status:</strong><br>AI Active (${escapeHtml(data.ai_provider)})`;
      statAiEl.textContent = "AI Active";
    } else {
      statusEl.innerHTML = `<strong>Service Status:</strong><br>Offline Rule Summary`;
      statAiEl.textContent = "Offline Mode";
    }
  } catch {
    statusEl.innerHTML = `<strong>Service Status:</strong><br>Serverless Ready`;
  }
}

function updateDashboardStats() {
  const items = getHistory();
  const el = document.getElementById("stat-total-scans");
  if (el) el.textContent = String(items.length);
}

function renderDashboardRecent() {
  const container = document.getElementById("dash-recent-list");
  const items = getHistory().slice(0, 4);
  if (!items.length) {
    container.innerHTML = `<p style="color:#526656; margin:0;">No scans saved yet. Scan a pesticide label to view history here.</p>`;
    return;
  }
  container.innerHTML = items
    .map(
      (item) => `
      <div class="field-box" style="margin-bottom:0.6rem; display:flex; justify-content:space-between; align-items:center; gap:0.5rem;">
        <div>
          <div class="field-label">${escapeHtml(item.created_at)} • ${escapeHtml(item.language)}</div>
          <div class="field-value"><strong>${escapeHtml(item.product_name)}</strong></div>
        </div>
        <button class="btn" onclick="openHistoryItem('${item.id}')">Open</button>
      </div>`
    )
    .join("");
}

function showScanError(msg) {
  const box = document.getElementById("scan-error-box");
  if (!msg) {
    box.style.display = "none";
    box.textContent = "";
    return;
  }
  box.style.display = "block";
  box.textContent = msg;
}

function handleSelectedFile(file) {
  showScanError("");
  if (!file) return;

  const ext = file.name ? file.name.slice(file.name.lastIndexOf(".")).toLowerCase() : "";
  if (!ALLOWED_EXTS.includes(ext) && !ALLOWED_MIMES.includes(file.type)) {
    showScanError(`Unsupported file format '${ext || file.type}'. Please upload a JPG, JPEG, or PNG image.`);
    return;
  }
  if (file.size > MAX_BYTES) {
    showScanError("Image exceeds the 15 MB limit. Please select a smaller image.");
    return;
  }

  const reader = new FileReader();
  reader.onload = () => {
    currentImageDataUrl = String(reader.result || "");
    currentFilename = file.name || "label.png";
    lastAnalysisResult = null;
    document.getElementById("scan-preview-img").src = currentImageDataUrl;
    document.getElementById("preview-card").style.display = "block";
    document.getElementById("results-container").style.display = "none";
    switchPage("scan");
  };
  reader.readAsDataURL(file);
}

function clearCurrentScan() {
  currentImageDataUrl = "";
  currentFilename = "label.png";
  lastAnalysisResult = null;
  document.getElementById("scan-file-input").value = "";
  document.getElementById("camera-file-input").value = "";
  document.getElementById("dash-file-input").value = "";
  document.getElementById("preview-card").style.display = "none";
  document.getElementById("results-container").style.display = "none";
  showScanError("");
}

function preprocessCanvasForOcr(dataUrl) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const scale = img.width < 1200 ? Math.min(1200 / img.width, 2.5) : 1;
      const w = Math.max(1, Math.round(img.width * scale));
      const h = Math.max(1, Math.round(img.height * scale));
      const canvas = document.createElement("canvas");
      canvas.width = w;
      canvas.height = h;
      const ctx = canvas.getContext("2d");
      ctx.drawImage(img, 0, 0, w, h);

      // Grayscale + contrast boost for cleaner Tesseract OCR
      const imageData = ctx.getImageData(0, 0, w, h);
      const data = imageData.data;
      const contrast = 1.25;
      for (let i = 0; i < data.length; i += 4) {
        const gray = 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
        const enhanced = Math.max(0, Math.min(255, (gray - 128) * contrast + 128));
        data[i] = enhanced;
        data[i + 1] = enhanced;
        data[i + 2] = enhanced;
      }
      ctx.putImageData(imageData, 0, 0);
      resolve(canvas.toDataURL("image/png"));
    };
    img.onerror = () => reject(new Error("Could not decode image file."));
    img.src = dataUrl;
  });
}

async function runScanPipeline() {
  if (!currentImageDataUrl) return;
  showScanError("");

  const btn = document.getElementById("btn-run-ocr");
  const progWrap = document.getElementById("ocr-progress-wrap");
  const progText = document.getElementById("ocr-progress-text");
  const progBar = document.getElementById("ocr-progress-bar");
  const ocrLang = document.getElementById("ocr-lang-select").value;
  const uiLang = document.getElementById("global-language").value;

  btn.disabled = true;
  progWrap.style.display = "block";
  progBar.style.width = "10%";
  progText.textContent = "Enhancing image for OCR...";

  try {
    const processedDataUrl = await preprocessCanvasForOcr(currentImageDataUrl);

    if (!window.Tesseract) {
      throw new Error("Tesseract.js OCR library failed to load. Check internet connection and reload.");
    }

    const ocrRes = await window.Tesseract.recognize(processedDataUrl, ocrLang, {
      logger: (m) => {
        if (m.status === "recognizing text") {
          const pct = Math.round((m.progress || 0) * 80) + 15;
          progBar.style.width = `${pct}%`;
          progText.textContent = `Running OCR (${Math.round((m.progress || 0) * 100)}%)...`;
        } else if (m.status) {
          progText.textContent = `OCR: ${m.status}...`;
        }
      },
    });

    const rawText = (ocrRes?.data?.text || "").trim();
    const confidence = Number(ocrRes?.data?.confidence || 0);

    progBar.style.width = "95%";
    progText.textContent = "Analyzing product & safety fields...";

    const apiRes = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ocr_text: rawText,
        image_base64: rawText.length < 12 ? currentImageDataUrl : "",
        language: uiLang,
        confidence,
      }),
    });

    const data = await apiRes.json();
    if (!apiRes.ok || !data.success) {
      throw new Error(data.error || "Could not detect readable label text. Try a clearer, well-lit photo.");
    }

    progBar.style.width = "100%";
    lastAnalysisResult = {
      ...data,
      imageDataUrl: currentImageDataUrl,
    };
    renderResults(lastAnalysisResult, document.getElementById("results-container"), true);
  } catch (err) {
    showScanError(err.message || "Failed to analyze label image.");
  } finally {
    btn.disabled = false;
    progWrap.style.display = "none";
  }
}

function toxicityPillClass(level) {
  const lower = (level || "").toLowerCase();
  if (lower.includes("extremely") || lower.includes("highly")) return "pill-red";
  if (lower.includes("moderately")) return "pill-amber";
  return "pill-green";
}

function renderFieldCards(obj, keys, labels, notDetectedToken) {
  return `<div class="grid-2">${keys
    .map((k) => {
      const val = obj[k] || notDetectedToken;
      const missing = val === "Not detected on label" || val === notDetectedToken;
      return `<div class="field-box">
        <div class="field-label">${escapeHtml(labels[k] || k)}</div>
        <div class="field-value ${missing ? "field-missing" : ""}">${escapeHtml(val)}</div>
      </div>`;
    })
    .join("")}</div>`;
}

function buildTxtReport(res) {
  const lines = [
    "============================================================",
    "AGRISCAN - PESTICIDE LABEL ANALYSIS REPORT",
    "============================================================",
    `Language     : ${res.language}`,
    `Toxicity Tag : ${res.toxicity_level}`,
    `OCR Conf.    : ${res.confidence}%`,
    "",
    "DISCLAIMER: Verify dosage and safety instructions on the physical bottle.",
    "",
    "--- PRODUCT INFORMATION (FROM OCR) ---",
  ];
  for (const [k, v] of Object.entries(res.product_info || {})) {
    lines.push(`${res.field_labels[k] || k}: ${v}`);
  }
  lines.push("", "--- SAFETY INFORMATION (FROM OCR) ---");
  for (const [k, v] of Object.entries(res.safety_info || {})) {
    lines.push(`${res.field_labels[k] || k}: ${v}`);
  }
  lines.push("", `--- SIMPLIFIED EXPLANATION (${res.explanation_source}) ---`, res.explanation || "", "", "--- RAW OCR TEXT ---", res.raw_ocr_text || "");
  return lines.join("\n");
}

function renderResults(res, container, allowSave) {
  container.style.display = "block";
  const productName = res.product_info?.product_name || "Scanned Pesticide Label";
  const pillCls = toxicityPillClass(res.toxicity_level);
  const notTok = res.not_detected_token || "Not detected on label";

  const warningText = res.safety_info?.warning_statements || notTok;
  const toxText = res.safety_info?.toxicity_warnings || notTok;

  container.innerHTML = `
    <div class="banner-warning">${escapeHtml(res.disclaimer || "")}</div>
    <div class="card">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.6rem;">
        <div>
          <h2 style="margin:0 0 0.4rem 0;">${escapeHtml(productName)}</h2>
          <span class="pill ${pillCls}">Toxicity: ${escapeHtml(res.toxicity_level)}</span>
          <span class="pill pill-green">OCR Confidence: ${escapeHtml(res.confidence)}%</span>
          <span class="pill pill-green">Detected Fields: ${escapeHtml(res.detected_fields)}/20</span>
        </div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card" style="text-align:center;">
        <h3 style="margin-top:0;">Uploaded Label</h3>
        ${res.imageDataUrl ? `<img src="${res.imageDataUrl}" class="preview-img" alt="Scanned Label" />` : `<p style="color:#526656;">No image preview stored.</p>`}
      </div>
      <div class="card">
        <h3 style="margin-top:0;">Product & Composition <em>(From OCR)</em></h3>
        ${renderFieldCards(res.product_info, ["product_name", "active_ingredients", "concentration", "chemical_composition", "manufacturer", "registration_number", "manufacturing_date", "expiry_date"], res.field_labels, notTok)}
      </div>
    </div>

    <div class="card">
      <h3 style="margin-top:0;">Dosage & Usage Instructions <em>(From OCR)</em></h3>
      ${renderFieldCards(res.product_info, ["recommended_crops", "target_pests", "dosage_information", "application_instructions"], res.field_labels, notTok)}
    </div>

    <div class="card">
      <h3 style="margin-top:0;">Safety Warnings & Precautions <em>(From OCR)</em></h3>
      ${warningText !== notTok && warningText !== "Not detected on label" ? `<div class="banner-danger"><strong>Warning Statements:</strong><br>${escapeHtml(warningText)}</div>` : ""}
      ${toxText !== notTok && toxText !== "Not detected on label" ? `<div class="banner-warning"><strong>Toxicity Alert:</strong><br>${escapeHtml(toxText)}</div>` : ""}
      ${renderFieldCards(res.safety_info, Object.keys(res.safety_info), res.field_labels, notTok)}
    </div>

    <div class="card">
      <h3 style="margin-top:0;">Simplified Farmer Explanation</h3>
      <p style="font-size:0.84rem; color:#526656; margin-top:0;">Source: ${escapeHtml(res.explanation_source)}</p>
      ${res.explanation_warning ? `<div class="banner-tip">${escapeHtml(res.explanation_warning)}</div>` : ""}
      <div style="white-space:pre-wrap; font-size:0.95rem;">${escapeHtml(res.explanation)}</div>
    </div>

    <div class="card no-print">
      <h3 style="margin-top:0;">Actions & Export</h3>
      <div style="display:flex; flex-wrap:wrap; gap:0.65rem;">
        ${allowSave ? `<button class="btn btn-primary" id="btn-save-scan">💾 Save Scan to History</button>` : ""}
        <button class="btn" id="btn-download-txt">📄 Download TXT Report</button>
        <button class="btn" id="btn-print-pdf">🖨️ Print / Save as PDF</button>
        <button class="btn" id="btn-copy-txt">📋 Copy Extracted Info</button>
      </div>
      <div id="save-feedback" style="margin-top:0.6rem; color:#1b5e20; font-weight:600;"></div>
      <details style="margin-top:0.85rem;">
        <summary style="cursor:pointer; font-weight:600;">View Raw OCR Extracted Text</summary>
        <textarea class="raw-ocr-box" readonly style="margin-top:0.5rem;">${escapeHtml(res.raw_ocr_text)}</textarea>
      </details>
    </div>
  `;

  if (allowSave) {
    container.querySelector("#btn-save-scan").addEventListener("click", () => {
      const history = getHistory();
      const entry = {
        id: String(Date.now()),
        created_at: new Date().toLocaleString(),
        product_name: productName,
        active_ingredients: res.product_info?.active_ingredients || notTok,
        ...res,
      };
      history.unshift(entry);
      setHistory(history.slice(0, 50));
      const btnSave = container.querySelector("#btn-save-scan");
      btnSave.disabled = true;
      btnSave.textContent = "✅ Saved to History";
      container.querySelector("#save-feedback").textContent = "Scan saved locally to your Scan History!";
    });
  }

  container.querySelector("#btn-download-txt").addEventListener("click", () => {
    const txt = buildTxtReport(res);
    const blob = new Blob([txt], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${productName.replace(/[^a-z0-9]/gi, "_").slice(0, 30) || "agriscan"}_report.txt`;
    a.click();
    URL.revokeObjectURL(url);
  });

  container.querySelector("#btn-print-pdf").addEventListener("click", () => window.print());

  container.querySelector("#btn-copy-txt").addEventListener("click", async () => {
    const txt = buildTxtReport(res);
    try {
      await navigator.clipboard.writeText(txt);
      container.querySelector("#save-feedback").textContent = "Copied extracted report to clipboard!";
    } catch {
      container.querySelector("#save-feedback").textContent = "Clipboard access denied; use Download TXT Report instead.";
    }
  });
}

function renderHistoryList() {
  const listEl = document.getElementById("history-list");
  const query = (document.getElementById("history-search").value || "").trim().toLowerCase();
  const items = getHistory().filter((item) => {
    if (!query) return true;
    const hay = `${item.product_name} ${item.active_ingredients} ${item.raw_ocr_text} ${JSON.stringify(item.product_info)}`.toLowerCase();
    return hay.includes(query);
  });

  if (!items.length) {
    listEl.innerHTML = `<div class="card" style="text-align:center;"><h4>No Matching Scans Found</h4><p style="color:#526656;">Scan a pesticide label and click Save Scan to History.</p></div>`;
    return;
  }

  listEl.innerHTML = items
    .map(
      (item) => `
      <div class="card" style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.8rem;">
        <div>
          <strong style="color:#1b5e20; font-size:1.05rem;">${escapeHtml(item.product_name)}</strong>
          <span class="pill pill-green" style="margin-left:0.5rem;">${escapeHtml(item.created_at)}</span>
          <div style="font-size:0.88rem; color:#324535; margin-top:0.35rem;">
            <strong>Active:</strong> ${escapeHtml(item.active_ingredients)} |
            <strong>Toxicity:</strong> ${escapeHtml(item.toxicity_level)}
          </div>
        </div>
        <div style="display:flex; gap:0.5rem;">
          <button class="btn btn-primary" onclick="openHistoryItem('${item.id}')">View Details</button>
          <button class="btn btn-danger" onclick="deleteHistoryItem('${item.id}')">Delete</button>
        </div>
      </div>`
    )
    .join("");
}

window.openHistoryItem = function (id) {
  const item = getHistory().find((x) => x.id === id);
  if (!item) return;
  switchPage("history");
  document.getElementById("history-list").style.display = "none";
  const detailEl = document.getElementById("history-detail-view");
  detailEl.style.display = "block";
  detailEl.innerHTML = `<div style="margin-bottom:0.75rem;"><button class="btn" id="btn-back-history">← Back to Scan History</button></div><div id="hist-detail-body"></div>`;
  detailEl.querySelector("#btn-back-history").addEventListener("click", () => {
    detailEl.style.display = "none";
    document.getElementById("history-list").style.display = "block";
  });
  renderResults(item, detailEl.querySelector("#hist-detail-body"), false);
};

window.deleteHistoryItem = function (id) {
  const updated = getHistory().filter((x) => x.id !== id);
  setHistory(updated);
  renderHistoryList();
};

async function openWebcam() {
  const box = document.getElementById("webcam-box");
  const video = document.getElementById("webcam-video");
  try {
    webcamStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
    video.srcObject = webcamStream;
    box.style.display = "block";
  } catch {
    showScanError("Camera access was denied or no webcam was found. You can upload an image file instead.");
  }
}

function closeWebcam() {
  if (webcamStream) {
    webcamStream.getTracks().forEach((tr) => tr.stop());
    webcamStream = null;
  }
  document.getElementById("webcam-box").style.display = "none";
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchPage(btn.dataset.page));
  });

  document.getElementById("cta-scan-new").addEventListener("click", () => switchPage("scan"));
  document.getElementById("dash-open-camera").addEventListener("click", () => {
    switchPage("scan");
    openWebcam();
  });

  document.getElementById("dash-file-input").addEventListener("change", (e) => handleSelectedFile(e.target.files[0]));
  document.getElementById("scan-file-input").addEventListener("change", (e) => handleSelectedFile(e.target.files[0]));
  document.getElementById("camera-file-input").addEventListener("change", (e) => handleSelectedFile(e.target.files[0]));

  document.getElementById("btn-run-ocr").addEventListener("click", runScanPipeline);
  document.getElementById("btn-remove-image").addEventListener("click", clearCurrentScan);
  document.getElementById("btn-webcam-toggle").addEventListener("click", openWebcam);
  document.getElementById("btn-webcam-close").addEventListener("click", closeWebcam);
  document.getElementById("btn-webcam-snap").addEventListener("click", () => {
    const video = document.getElementById("webcam-video");
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth || 1280;
    canvas.height = video.videoHeight || 720;
    canvas.getContext("2d").drawImage(video, 0, 0);
    currentImageDataUrl = canvas.toDataURL("image/jpeg", 0.92);
    currentFilename = "camera_capture.jpg";
    document.getElementById("scan-preview-img").src = currentImageDataUrl;
    document.getElementById("preview-card").style.display = "block";
    document.getElementById("results-container").style.display = "none";
    closeWebcam();
  });

  document.getElementById("history-search").addEventListener("input", renderHistoryList);
  document.getElementById("btn-clear-history").addEventListener("click", () => {
    if (confirm("Delete all saved scans from browser history?")) {
      setHistory([]);
      renderHistoryList();
    }
  });

  document.getElementById("global-language").addEventListener("change", async () => {
    if (lastAnalysisResult && document.getElementById("results-container").style.display !== "none") {
      const uiLang = document.getElementById("global-language").value;
      const apiRes = await fetch("/api/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ocr_text: lastAnalysisResult.raw_ocr_text,
          language: uiLang,
          confidence: lastAnalysisResult.confidence,
        }),
      });
      const updated = await apiRes.json();
      if (updated.success) {
        lastAnalysisResult = { ...updated, imageDataUrl: lastAnalysisResult.imageDataUrl };
        renderResults(lastAnalysisResult, document.getElementById("results-container"), true);
      }
    }
  });

  updateDashboardStats();
  renderDashboardRecent();
  checkApiHealth();
});
