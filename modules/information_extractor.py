"""
Structured pesticide label information extractor for AgriScan.

Parses raw OCR text into organized product details and safety precautions using
domain-specific patterns. Strictly avoids inventing missing values—any field
not found in the OCR text is returned as "Not detected on label".
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Dict, List, Optional, Tuple

NOT_DETECTED = "Not detected on label"

PRODUCT_FIELD_LABELS: Dict[str, str] = {
    "product_name": "Product Name",
    "active_ingredients": "Active Ingredients",
    "chemical_composition": "Chemical Composition",
    "concentration": "Concentration / Formulation",
    "manufacturer": "Manufacturer",
    "registration_number": "Registration Number",
    "recommended_crops": "Recommended Crops",
    "target_pests": "Target Pests / Diseases / Weeds",
    "application_instructions": "Application Instructions",
    "dosage_information": "Dosage Information",
    "expiry_date": "Expiry Date",
    "manufacturing_date": "Manufacturing Date",
}

SAFETY_FIELD_LABELS: Dict[str, str] = {
    "warning_statements": "Warning Statements",
    "protective_equipment": "Protective Equipment (PPE)",
    "first_aid": "First-Aid Instructions",
    "toxicity_warnings": "Toxicity Warnings",
    "storage_precautions": "Storage Precautions",
    "environmental_precautions": "Environmental Precautions",
    "reentry_interval": "Re-entry Interval (REI)",
    "preharvest_interval": "Pre-Harvest Interval (PHI)",
}


@dataclass
class ExtractedLabelData:
    """Complete structured output extracted from pesticide label OCR text."""

    # Product & Usage Information (12 fields)
    product_name: str = NOT_DETECTED
    active_ingredients: str = NOT_DETECTED
    chemical_composition: str = NOT_DETECTED
    concentration: str = NOT_DETECTED
    manufacturer: str = NOT_DETECTED
    registration_number: str = NOT_DETECTED
    recommended_crops: str = NOT_DETECTED
    target_pests: str = NOT_DETECTED
    application_instructions: str = NOT_DETECTED
    dosage_information: str = NOT_DETECTED
    expiry_date: str = NOT_DETECTED
    manufacturing_date: str = NOT_DETECTED

    # Safety Information (8 fields)
    warning_statements: str = NOT_DETECTED
    protective_equipment: str = NOT_DETECTED
    first_aid: str = NOT_DETECTED
    toxicity_warnings: str = NOT_DETECTED
    storage_precautions: str = NOT_DETECTED
    environmental_precautions: str = NOT_DETECTED
    reentry_interval: str = NOT_DETECTED
    preharvest_interval: str = NOT_DETECTED

    # Derived metadata (based strictly on extracted text)
    toxicity_level: str = "Not specified on label"
    detected_product_fields: int = 0
    detected_safety_fields: int = 0

    def product_dict(self) -> Dict[str, str]:
        """Return the 12 product/usage fields as an ordered dictionary."""
        return {key: getattr(self, key) for key in PRODUCT_FIELD_LABELS}

    def safety_dict(self) -> Dict[str, str]:
        """Return the 8 safety fields as an ordered dictionary."""
        return {key: getattr(self, key) for key in SAFETY_FIELD_LABELS}

    def to_dict(self) -> Dict[str, object]:
        """Serialize the full dataclass to a plain dictionary."""
        return asdict(self)


def _normalize_text(raw_text: str) -> str:
    """Clean OCR artifacts while keeping line breaks for section parsing."""
    lines = []
    for line in raw_text.splitlines():
        cleaned = re.sub(r"[ \t]+", " ", line).strip()
        if cleaned:
            lines.append(cleaned)
    return "\n".join(lines)


def _match_labeled_value(text: str, label_patterns: List[str], max_lines: int = 2) -> Optional[str]:
    """Extract value following a field label such as 'Active Ingredient: ...'."""
    for pattern in label_patterns:
        # Try single-line or multi-line capture up to the next obvious heading
        regex = re.compile(
            rf"(?im)^(?:{pattern})\s*[:\-–]?\s*(.+?)(?=\n(?:[A-Z][A-Za-z /()-]{{2,32}}:)|\Z)",
            re.DOTALL,
        )
        match = regex.search(text)
        if match:
            value = match.group(1).strip()
            lines = [ln.strip() for ln in value.splitlines() if ln.strip()][:max_lines]
            joined = " ".join(lines).strip(" :-–|,")
            if len(joined) >= 2:
                return joined

        # Inline fallback if label appears mid-line
        inline_regex = re.compile(rf"(?im)\b(?:{pattern})\s*[:\-–]\s*([^\n]+)")
        inline_match = inline_regex.search(text)
        if inline_match:
            val = inline_match.group(1).strip(" :-–|,")
            if len(val) >= 2:
                return val
    return None


def _collect_matching_sentences(text: str, keywords: List[str], limit: int = 3) -> Optional[str]:
    """Collect distinct lines/sentences matching any safety or usage keyword."""
    chunks = re.split(r"(?<=[.!?])\s+|\n+", text)
    hits: List[str] = []
    seen = set()
    for chunk in chunks:
        cleaned = chunk.strip(" •-*-\t")
        if len(cleaned) < 6:
            continue
        lower = cleaned.lower()
        if any(re.search(kw, lower) for kw in keywords):
            norm = lower
            if norm not in seen:
                seen.add(norm)
                hits.append(cleaned)
            if len(hits) >= limit:
                break
    return "; ".join(hits) if hits else None


def _extract_product_name(lines: List[str], text: str) -> str:
    """Detect product name from explicit label or prominent brand/formulation header."""
    explicit = _match_labeled_value(
        text,
        [r"product\s*name", r"brand\s*name", r"trade\s*name", r"name\s*of\s*product"],
        max_lines=1,
    )
    if explicit:
        return explicit

    # Look for a prominent product title line containing formulation codes (EC, SL, WP, WG, SC, SG, FS)
    formulation_line = re.compile(
        r"^([A-Z0-9][A-Za-z0-9\-\+\s]{2,45}\b\d{1,3}(?:\.\d+)?\s*%?\s*(?:EC|SL|WP|WG|WDG|SC|SG|SP|FS|EW|CS|OD|GR))\b"
    )
    for line in lines[:8]:
        m = formulation_line.search(line)
        if m:
            return m.group(1).strip()

    # Otherwise inspect top non-generic header lines (skip pure warnings or reg lines)
    skip_words = (
        "keep out",
        "warning",
        "danger",
        "caution",
        "poison",
        "read label",
        "batch",
        "mfg",
        "exp",
        "net content",
        "for agricultural",
        "insecticide",
        "herbicide",
        "fungicide",
    )
    for line in lines[:5]:
        lower = line.lower()
        if any(sw in lower for sw in skip_words):
            continue
        if 3 <= len(line) <= 50 and re.search(r"[A-Za-z]{3,}", line):
            return line
    return NOT_DETECTED


def _extract_concentration_and_composition(text: str) -> Tuple[str, str]:
    """Extract chemical composition lines and concentration percentages/formulations."""
    composition = _match_labeled_value(
        text,
        [
            r"chemical\s*composition",
            r"composition",
            r"contains",
            r"ingredients",
        ],
        max_lines=3,
    )

    # Find percentage concentrations & formulation codes (e.g., 25% EC, 17.8% SL, 50% w/w)
    conc_matches = re.findall(
        r"\b\d{1,3}(?:\.\d+)?\s*%\s*(?:w/w|w/v|v/v|EC|SL|WP|WG|WDG|SC|SG|SP|FS|EW|CS|OD|GR|a\.?i\.?)?\b(?:\s*(?:EC|SL|WP|WG|WDG|SC|SG|SP|FS|EW|CS|OD|GR))?",
        text,
        flags=re.IGNORECASE,
    )
    unique_conc: List[str] = []
    for item in conc_matches:
        norm = re.sub(r"\s+", " ", item).strip()
        if norm and norm.lower() not in {c.lower() for c in unique_conc}:
            unique_conc.append(norm)

    concentration = _match_labeled_value(
        text, [r"concentration", r"strength", r"formulation"], max_lines=1
    )
    if not concentration and unique_conc:
        concentration = ", ".join(unique_conc[:4])

    if not composition:
        # Look for lines containing a chemical name + percentage
        comp_lines = []
        for line in text.splitlines():
            if re.search(r"\d+(?:\.\d+)?\s*%", line) and re.search(r"[A-Za-z]{4,}", line):
                if not re.search(r"(?:humidity|moisture|discount|tax|gst)", line, re.I):
                    comp_lines.append(line.strip())
        if comp_lines:
            composition = "; ".join(comp_lines[:3])

    return (composition or NOT_DETECTED), (concentration or NOT_DETECTED)


def _extract_active_ingredients(text: str, composition: str) -> str:
    """Extract active ingredient(s) from label headers or chemical composition text."""
    labeled = _match_labeled_value(
        text,
        [
            r"active\s*ingredients?",
            r"technical\s*name",
            r"common\s*name",
            r"a\.?i\.?",
        ],
        max_lines=2,
    )
    if labeled:
        return labeled

    # Extract chemical-looking names paired with a percentage in composition or full text
    source = composition if composition != NOT_DETECTED else text
    chem_matches = re.findall(
        r"\b([A-Z][a-z]+(?:-[a-z]+)?(?:\s+[A-Z]?[a-z]+){0,2})\s+\d{1,3}(?:\.\d+)?\s*%",
        source,
    )
    blacklist = {
        "net",
        "total",
        "inert",
        "other",
        "adjuvant",
        "water",
        "solvent",
        "surfactant",
        "emulsifier",
        "carrier",
        "ingredients",
        "composition",
        "purity",
        "minimum",
        "maximum",
    }
    filtered: List[str] = []
    for name in chem_matches:
        tokens = {t.lower() for t in name.split()}
        if tokens & blacklist:
            continue
        if name not in filtered:
            filtered.append(name)
    if filtered:
        return ", ".join(filtered[:4])
    return NOT_DETECTED


def _extract_dates(text: str) -> Tuple[str, str]:
    """Extract manufacturing and expiry dates using explicit date keywords."""
    date_pattern = (
        r"(?:\d{1,2}[\/\-\.]\d{1,2}[\/\-\.]\d{2,4}"
        r"|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[\s,\-\.]*\d{2,4}"
        r"|\d{2}[\/\-]\d{4})"
    )

    mfg_match = re.search(
        rf"(?i)(?:mfg\.?\s*date|manufacturing\s*date|date\s*of\s*mfg\.?|dom|manufactured\s*on)\s*[:\-–]?\s*({date_pattern})",
        text,
    )
    exp_match = re.search(
        rf"(?i)(?:exp\.?\s*date|expiry\s*date|date\s*of\s*expiry|use\s*before|best\s*before|valid\s*upto|doe)\s*[:\-–]?\s*({date_pattern})",
        text,
    )

    mfg_date = mfg_match.group(1).strip() if mfg_match else NOT_DETECTED
    exp_date = exp_match.group(1).strip() if exp_match else NOT_DETECTED

    if mfg_date == NOT_DETECTED:
        labeled_mfg = _match_labeled_value(
            text, [r"mfg\.?\s*date", r"manufacturing\s*date", r"date\s*of\s*mfg\.?"], max_lines=1
        )
        if labeled_mfg:
            mfg_date = labeled_mfg

    if exp_date == NOT_DETECTED:
        labeled_exp = _match_labeled_value(
            text, [r"exp\.?\s*date", r"expiry\s*date", r"best\s*before", r"use\s*before"], max_lines=1
        )
        if labeled_exp:
            exp_date = labeled_exp

    return mfg_date, exp_date


def _extract_dosage(text: str) -> str:
    """Extract dosage amounts and dilution instructions."""
    labeled = _match_labeled_value(
        text,
        [r"dosage", r"dose", r"dilution", r"recommended\s*dose", r"rate\s*of\s*application"],
        max_lines=3,
    )
    if labeled:
        return labeled

    dosage_hits = re.findall(
        r"[^.\n;]*\b\d+(?:\.\d+)?(?:\s*[-–to]+\s*\d+(?:\.\d+)?)?\s*(?:ml|l|ltr|litre|liter|g|gm|grams|kg|oz|fl\s*oz)\s*(?:/|per)\s*(?:l|litre|liter|water|acre|ha|hectare|pump|tank|15\s*l|15l)\b[^.\n;]*",
        text,
        flags=re.IGNORECASE,
    )
    cleaned: List[str] = []
    for hit in dosage_hits:
        item = hit.strip(" :-•")
        if item and item not in cleaned:
            cleaned.append(item)
    return "; ".join(cleaned[:3]) if cleaned else NOT_DETECTED


def _detect_toxicity_level(text: str) -> str:
    """Infer standardized toxicity classification only if explicitly present on label."""
    lower = text.lower()
    if re.search(r"\bextremely\s*toxic\b|\bdanger\s*[-–]?\s*poison\b|\bclass\s*i[a]?\b", lower):
        return "Extremely Toxic (Class I)"
    if re.search(r"\bhighly\s*toxic\b|\bred\s*triangle\b|\bpoison\b", lower):
        return "Highly Toxic"
    if re.search(r"\bmoderately\s*toxic\b|\byellow\s*triangle\b|\bwarning\b", lower):
        return "Moderately Toxic"
    if re.search(r"\bslightly\s*toxic\b|\bblue\s*triangle\b|\bgreen\s*triangle\b|\bcaution\b", lower):
        return "Slightly Toxic / Caution"
    return "Not specified on label"


def extract_pesticide_info(raw_text: str) -> ExtractedLabelData:
    """Parse OCR text into structured pesticide product and safety fields.

    Every field defaults to 'Not detected on label' unless explicitly supported
    by the input OCR text.
    """
    if not raw_text or not raw_text.strip():
        return ExtractedLabelData()

    text = _normalize_text(raw_text)
    lines = text.splitlines()

    product_name = _extract_product_name(lines, text)
    composition, concentration = _extract_concentration_and_composition(text)
    active_ingredients = _extract_active_ingredients(text, composition)

    manufacturer = (
        _match_labeled_value(
            text,
            [
                r"manufactured\s*by",
                r"manufacturer",
                r"marketed\s*by",
                r"formulated\s*by",
                r"packed\s*by",
                r"company",
            ],
            max_lines=2,
        )
        or _collect_matching_sentences(
            text,
            [r"\b(?:pvt\.?\s*ltd|limited|agro\s*chem|cropscience|crop\s*care|industries)\b"],
            limit=1,
        )
        or NOT_DETECTED
    )

    registration_number = (
        _match_labeled_value(
            text,
            [
                r"reg(?:istration)?\.?\s*no\.?",
                r"cib\s*(?:&|and)?\s*rc\s*reg(?:istration)?\.?\s*no\.?",
                r"epa\s*reg\.?\s*no\.?",
                r"mfg\.?\s*lic(?:ense|ence)?\.?\s*no\.?",
                r"cir\s*no\.?",
            ],
            max_lines=1,
        )
        or NOT_DETECTED
    )

    recommended_crops = (
        _match_labeled_value(
            text,
            [r"recommended\s*crops?", r"crops?", r"for\s*use\s*on", r"target\s*crops?"],
            max_lines=3,
        )
        or NOT_DETECTED
    )

    target_pests = (
        _match_labeled_value(
            text,
            [
                r"target\s*pests?",
                r"pests?\s*(?:controlled)?",
                r"insects?\s*controlled",
                r"weeds?\s*controlled",
                r"diseases?\s*controlled",
                r"controls?",
            ],
            max_lines=3,
        )
        or NOT_DETECTED
    )

    application_instructions = (
        _match_labeled_value(
            text,
            [
                r"directions?\s*for\s*use",
                r"method\s*of\s*application",
                r"application\s*instructions?",
                r"how\s*to\s*(?:use|apply)",
                r"usage\s*instructions?",
            ],
            max_lines=4,
        )
        or _collect_matching_sentences(
            text,
            [r"\b(?:foliar\s*spray|knapsack|spray\s*uniformly|drench|mix\s+with\s+water|apply\s+at)\b"],
            limit=2,
        )
        or NOT_DETECTED
    )

    dosage_information = _extract_dosage(text)
    manufacturing_date, expiry_date = _extract_dates(text)

    # Safety fields
    warning_statements = (
        _match_labeled_value(
            text,
            [r"warnings?", r"caution", r"precautions?", r"safety\s*warnings?", r"danger"],
            max_lines=3,
        )
        or _collect_matching_sentences(
            text,
            [
                r"\bkeep\s+out\s+of\s+reach\s+of\s+children\b",
                r"\bdo\s+not\s+(?:eat|drink|smoke|inhale|swallow)\b",
                r"\bdanger\b|\bwarning\b|\bcaution\b|\bpoison\b",
            ],
            limit=3,
        )
        or NOT_DETECTED
    )

    protective_equipment = (
        _match_labeled_value(
            text,
            [
                r"protective\s*(?:clothing|equipment|gear)",
                r"personal\s*protective\s*equipment",
                r"ppe",
            ],
            max_lines=3,
        )
        or _collect_matching_sentences(
            text,
            [r"\b(?:gloves|mask|respirator|goggles|apron|boots|protective\s+clothing|face\s+shield)\b"],
            limit=2,
        )
        or NOT_DETECTED
    )

    first_aid = (
        _match_labeled_value(
            text,
            [r"first\s*aid(?:\s*instructions?)?", r"antidote", r"emergency\s*treatment"],
            max_lines=4,
        )
        or _collect_matching_sentences(
            text,
            [
                r"\b(?:first\s*aid|antidote|if\s+swallowed|if\s+in\s+eyes|if\s+on\s+skin|call\s+a\s+doctor|medical\s+attention|wash\s+with\s+(?:plenty\s+of\s+)?water)\b"
            ],
            limit=3,
        )
        or NOT_DETECTED
    )

    toxicity_warnings = (
        _match_labeled_value(
            text,
            [r"toxicity(?:\s*warning)?", r"hazard\s*(?:class|statement)", r"symptoms\s*of\s*poisoning"],
            max_lines=3,
        )
        or _collect_matching_sentences(
            text,
            [r"\b(?:toxic|poison|harmful\s+if|fatal\s+if|red\s+triangle|yellow\s+triangle|blue\s+triangle|green\s+triangle)\b"],
            limit=2,
        )
        or NOT_DETECTED
    )

    storage_precautions = (
        _match_labeled_value(
            text,
            [r"storage(?:\s*(?:and\s*disposal|precautions?|instructions?))?", r"store\s*in"],
            max_lines=3,
        )
        or _collect_matching_sentences(
            text,
            [r"\b(?:store\s+in|cool\s*(?:and)?\s*dry\s*place|away\s+from\s+(?:food|feed|heat|sunlight)|original\s+container|dispose\s+of)\b"],
            limit=2,
        )
        or NOT_DETECTED
    )

    environmental_precautions = (
        _match_labeled_value(
            text,
            [r"environmental\s*(?:hazards?|precautions?)", r"ecotoxicity"],
            max_lines=3,
        )
        or _collect_matching_sentences(
            text,
            [r"\b(?:honey\s*bees?|fish|aquatic|waterways|ponds|rivers|wildlife|birds|do\s+not\s+contaminate\s+water)\b"],
            limit=2,
        )
        or NOT_DETECTED
    )

    reentry_interval = (
        _match_labeled_value(
            text,
            [r"re-?entry\s*interval", r"rei", r"restricted\s*entry\s*interval"],
            max_lines=2,
        )
        or _collect_matching_sentences(
            text,
            [r"\b(?:re-?entry|do\s+not\s+enter\s+(?:treated\s+)?area\s+for)\b"],
            limit=1,
        )
        or NOT_DETECTED
    )

    preharvest_interval = (
        _match_labeled_value(
            text,
            [r"pre-?harvest\s*interval", r"phi", r"waiting\s*period", r"days?\s*before\s*harvest"],
            max_lines=2,
        )
        or _collect_matching_sentences(
            text,
            [r"\b(?:waiting\s*period|pre-?harvest|before\s+harvest(?:ing)?)\b"],
            limit=1,
        )
        or NOT_DETECTED
    )

    data = ExtractedLabelData(
        product_name=product_name,
        active_ingredients=active_ingredients,
        chemical_composition=composition,
        concentration=concentration,
        manufacturer=manufacturer,
        registration_number=registration_number,
        recommended_crops=recommended_crops,
        target_pests=target_pests,
        application_instructions=application_instructions,
        dosage_information=dosage_information,
        expiry_date=expiry_date,
        manufacturing_date=manufacturing_date,
        warning_statements=warning_statements,
        protective_equipment=protective_equipment,
        first_aid=first_aid,
        toxicity_warnings=toxicity_warnings,
        storage_precautions=storage_precautions,
        environmental_precautions=environmental_precautions,
        reentry_interval=reentry_interval,
        preharvest_interval=preharvest_interval,
        toxicity_level=_detect_toxicity_level(text),
    )

    data.detected_product_fields = sum(
        1 for val in data.product_dict().values() if val != NOT_DETECTED
    )
    data.detected_safety_fields = sum(
        1 for val in data.safety_dict().values() if val != NOT_DETECTED
    )
    return data
