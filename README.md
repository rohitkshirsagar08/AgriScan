# AgriScan – AI-Powered Pesticide Label Reader

AgriScan is an agricultural technology web application built with **Python**, **Streamlit**, **OpenCV**, **Tesseract OCR**, and **SQLite** to help farmers read and understand complex pesticide bottle and packet labels in simple, accessible language.

---

## 1. Introduction

Farmers often encounter small-print pesticide labels filled with technical chemical names, formulation codes (`17.8% SL`, `25% EC`, `50% WP`), dosage units, and critical safety warnings. Misreading a label can lead to crop damage, unsafe spraying, or accidental poisoning.

**AgriScan** lets users upload or capture a photograph of a pesticide label, enhances the image with OpenCV, extracts real text using Tesseract OCR, organizes key product and safety details, highlights warnings, provides simplified farmer-friendly explanations (via a configurable AI API or an offline rule-based fallback), and translates content into **English**, **Hindi**, and **Marathi**.

---

## 2. Key Features

- **Image Upload & Camera Scanning:** Supports `JPG`, `JPEG`, and `PNG` uploads plus live webcam/mobile camera capture with preview and remove/replace controls.
- **Real OCR with Image Preprocessing:** Uses OpenCV (EXIF orientation fix, upscaling, skew detection, denoising, CLAHE contrast enhancement, adaptive/Otsu thresholding) and multi-pass Tesseract OCR (including 90°/180°/270° rotation detection).
- **Quality & Format Validation:** Detects blurry, dark, low-resolution, or unreadable images and rejects unsupported file formats with clear user guidance.
- **Structured Information Detection (20 Fields):**
  - **Product Details:** Product name, active ingredients, chemical composition, concentration/formulation, manufacturer, registration number, recommended crops, target pests, application instructions, dosage, manufacturing date, and expiry date.
  - **Safety Information:** Warning statements, protective equipment (PPE), first-aid instructions, toxicity warnings, storage precautions, environmental precautions, re-entry interval (REI), and pre-harvest interval (PHI).
  - *Strict Grounding:* Never invents missing fields—displays `"Not detected on label"` when unavailable.
- **Configurable AI Explanation + Offline Fallback:** Connects to OpenAI, Google Gemini, Ollama, or any OpenAI-compatible API via environment variables. Automatically falls back to a deterministic rule-based summary if no API key is configured.
- **Multi-Language Support:** Supports **English**, **Hindi**, and **Marathi** UI and result translation while preserving technical chemical names and numerical dosages.
- **SQLite Scan History:** Save, search, inspect, export (`TXT` / `PDF`), copy, and delete past scans locally.

---

## 3. Technology Stack

| Layer | Technology |
| :--- | :--- |
| Programming Language | Python 3.10+ |
| Frontend Dashboard | Streamlit + Custom CSS |
| Image Processing | OpenCV (`opencv-python-headless`) & Pillow |
| OCR Engine | Tesseract OCR (`pytesseract`) |
| Database | SQLite (`sqlite3`) |
| AI Explanation | Configurable REST client (OpenAI / Gemini / Ollama / OpenAI-compatible) |
| PDF Reports | `fpdf2` |
| Testing | `pytest` |

---

## 4. Installation Instructions

### Step 1: Install Tesseract OCR (System Dependency)

AgriScan uses **Tesseract OCR** for optical character recognition.

- **macOS (Homebrew):**
  ```bash
  brew install tesseract
  brew install tesseract-lang   # Optional: installs Hindi (hin) and Marathi (mar) packs
  ```
- **Ubuntu / Debian Linux:**
  ```bash
  sudo apt-get update
  sudo apt-get install -y tesseract-ocr tesseract-ocr-hin tesseract-ocr-mar
  ```
- **Windows:**
  Download and install the Tesseract Windows installer from the UB Mannheim Tesseract repository, then add its installation folder (e.g. `C:\Program Files\Tesseract-OCR`) to `PATH` or set `TESSERACT_CMD` in `.env`.

Verify Tesseract installation:
```bash
tesseract --version
tesseract --list-langs
```

### Step 2: Create and Activate a Python Virtual Environment

```bash
cd AgriScan
python3 -m venv .venv
```

- **macOS / Linux:**
  ```bash
  source .venv/bin/activate
  ```
- **Windows (PowerShell):**
  ```powershell
  .venv\Scripts\Activate.ps1
  ```

### Step 3: Install Python Dependencies

For running the **local Streamlit + OpenCV + Tesseract desktop/web app**:

```bash
pip install -r requirements-local.txt
```

*(Note: `requirements.txt` at the repository root is kept lightweight for Vercel Python Serverless deployment.)*

---

## 5. Environment Variable Configuration (Optional AI Service)

AgriScan works **completely offline** for OCR, extraction, safety highlighting, and SQLite scan history without any API key.

To enable LLM-powered explanations, copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

Edit `.env` with your preferred provider (never commit `.env` to Git):

```env
# Supported: openai | gemini | openai_compatible | ollama
AI_PROVIDER=openai
AI_API_KEY=your_api_key_here
AI_MODEL=gpt-4o-mini
AI_BASE_URL=
```

- **Using Google Gemini:** set `AI_PROVIDER=gemini`, `AI_MODEL=gemini-2.0-flash`, and your `AI_API_KEY`.
- **Using Local Ollama (no API key needed):** set `AI_PROVIDER=ollama`, `AI_MODEL=llama3.1`, and `AI_BASE_URL=http://localhost:11434/v1`.

---

## 6. How to Run the Application Locally (Streamlit)

Make sure your virtual environment is active, then run:

```bash
streamlit run app.py
```

Open the local URL displayed in the terminal (typically `http://localhost:8501`) in your web browser.

---

## 6B. Deploy on Vercel (Production Web App)

AgriScan includes a Vercel-native deployment setup:

- `public/` — Responsive agricultural dashboard, camera/file upload, canvas image enhancement, browser-side **Tesseract.js** OCR (`eng`, `hin`, `mar`), and local browser scan history.
- `api/analyze.py` & `api/health.py` — Lightweight Python serverless endpoints reusing `modules/information_extractor.py`, `modules/ai_explainer.py`, and `modules/translator.py`.
- `vercel.json` — Configures Vercel to serve `public/` and deploy `api/*.py` within the serverless size limit using the minimal root `requirements.txt`.

**To deploy on Vercel:**
1. Go to https://vercel.com/new and import `rohitkshirsagar08/AgriScan`.
2. Leave the **Framework Preset** as `Other` (handled automatically by `vercel.json`).
3. *(Optional)* Add `AI_PROVIDER`, `AI_API_KEY`, and `AI_MODEL` in **Project Settings → Environment Variables** (works in offline rule-based mode without any key).
4. Click **Deploy**.

---

## 7. Running Tests

Execute the automated test suite covering OCR, blurred/unsupported images, information extraction, SQLite CRUD, AI configuration, offline fallback, translation, and report generation:

```bash
pytest -v
```

---

## 8. Project Folder Structure

```text
AgriScan/
├── app.py                        # Main Streamlit entrypoint, CSS injection, sidebar & routing
├── requirements.txt              # Python package dependencies
├── README.md                     # Project documentation
├── .env.example                  # Environment variable template
├── .gitignore                    # Git ignore rules (.env, *.db, uploads, venv)
├── .streamlit/
│   └── config.toml               # Streamlit light green theme & navigation settings
├── modules/
│   ├── __init__.py
│   ├── image_processing.py       # Validation, quality checks, EXIF fix, deskew, OpenCV filters
│   ├── ocr_engine.py             # Tesseract OCR integration, rotation handling, scoring
│   ├── information_extractor.py  # 20-field product & safety parser (no hallucination)
│   ├── ai_explainer.py           # Configurable LLM client + offline rule-based fallback
│   ├── translator.py             # English / Hindi / Marathi UI & field translation
│   ├── database.py               # SQLite scan history CRUD & search
│   └── report_generator.py       # Downloadable TXT & PDF report builder
├── pages/
│   ├── __init__.py
│   ├── dashboard.py              # Main dashboard with quick upload, stats & recent scans
│   ├── scan.py                   # Image/camera upload, OCR execution, and full scan results
│   ├── history.py                # Searchable SQLite scan history & delete/export actions
│   ├── safety.py                 # Farmer safety guidelines, toxicity colors & first aid
│   ├── about.py                  # Architecture overview & first-time user guide
│   └── settings.py               # Language, session AI overrides & system diagnostics
├── assets/
│   ├── logo.png                  # AgriScan brand icon
│   └── styles.css                # Custom agricultural green dashboard stylesheet
├── database/
│   └── .gitkeep                  # Holds agriscan.db at runtime
├── uploads/
│   └── .gitkeep                  # Holds saved scan label images
└── tests/
    └── test_agriscan.py          # End-to-end automated verification tests
```

---

## 9. Troubleshooting

- **`Tesseract OCR binary was not found`:**
  Install Tesseract OCR (see Step 1) or uncomment and set `TESSERACT_CMD=/opt/homebrew/bin/tesseract` (macOS) in your `.env` file.
- **No text detected or low OCR confidence:**
  Ensure the bottle label is brightly lit without glare, hold the camera steady, and crop/zoom closer to the text block rather than the whole bottle.
- **AI explanation shows "Offline Rule-Based Summary":**
  This means `AI_API_KEY` is not set or the external AI endpoint could not be reached. OCR scanning, extraction, safety alerts, and history continue working normally.
- **Hindi / Marathi characters in PDF:**
  If a system Unicode font is unavailable on your OS, plain-text (`.txt`) download preserves full UTF-8 Hindi/Marathi Devanagari text cleanly.
