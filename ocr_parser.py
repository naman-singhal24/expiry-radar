"""OCR extraction, Indian medicine expiry-date normalization, and sample strip/invoice generator."""

from __future__ import annotations

import calendar
import io
import json
import os
import re
import shutil
import urllib.request
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from PIL import Image, ImageDraw, ImageFont

MONTH_MAP = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "SEPT": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}


@dataclass(frozen=True)
class ParsedStrip:
    medicine_name: str
    batch_no: str
    expiry_date: str | None
    expiry_confidence: str  # High | Medium | Low
    raw_expiry_text: str
    mrp: float | None
    purchase_rate: float | None
    qty: int | None
    raw_text: str
    ocr_engine: str


def normalize_expiry_date(text: str) -> tuple[str | None, str, str]:
    """Extract and normalize Indian medicine expiry strings to YYYY-MM-DD (last day of month).

    Returns (iso_date_or_none, confidence, matched_fragment).
    """
    cleaned = text.upper()

    # 1. Explicit YYYY-MM-DD or DD/MM/YYYY
    m_full = re.search(
        r"(?:EXP(?:\.|IRY)?|USE\s+BEFORE|BB)?[:\s\-]*(\d{4})[-/\.](\d{1,2})[-/\.](\d{1,2})",
        cleaned,
    )
    if m_full:
        yr, mo, dy = int(m_full.group(1)), int(m_full.group(2)), int(m_full.group(3))
        if 1 <= mo <= 12 and 1 <= dy <= 31 and 2020 <= yr <= 2040:
            return date(yr, mo, min(dy, calendar.monthrange(yr, mo)[1])).isoformat(), "High", m_full.group(0).strip()

    # 2. Month name + Year: "EXP MAR 2027", "MAR 27", "EXP: NOV-26"
    m_word = re.search(
        r"(?:EXP(?:\.|IRY)?|USE\s+BEFORE)?[:\s\-]*\b(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|SEPT|OCT|NOV|DEC)[A-Z]*[\s\-/\.]*(\d{2,4})\b",
        cleaned,
    )
    if m_word:
        mo = MONTH_MAP[m_word.group(1)]
        yr_raw = int(m_word.group(2))
        yr = 2000 + yr_raw if yr_raw < 100 else yr_raw
        if 2020 <= yr <= 2040:
            last_day = calendar.monthrange(yr, mo)[1]
            conf = "High" if "EXP" in m_word.group(0) or "USE" in m_word.group(0) else "Medium"
            return date(yr, mo, last_day).isoformat(), conf, m_word.group(0).strip()

    # 3. Numeric MM/YY or MM/YYYY with or without EXP prefix: "EXP 03/27", "03-2027", "11.26"
    m_num = re.search(
        r"(?:EXP(?:\.|IRY)?|USE\s+BEFORE)?[:\s\-]*\b(0?[1-9]|1[0-2])[/\-\.](\d{2}|\d{4})\b",
        cleaned,
    )
    if m_num:
        mo = int(m_num.group(1))
        yr_raw = int(m_num.group(2))
        yr = 2000 + yr_raw if yr_raw < 100 else yr_raw
        if 2020 <= yr <= 2040:
            last_day = calendar.monthrange(yr, mo)[1]
            conf = "High" if ("EXP" in m_num.group(0) or "USE" in m_num.group(0)) else "Medium"
            return date(yr, mo, last_day).isoformat(), conf, m_num.group(0).strip()

    return None, "Low", ""


def parse_label_text(raw_text: str, ocr_engine: str = "manual-text") -> ParsedStrip:
    """Parse medicine name, batch number, expiry date, MRP, and qty from raw OCR text."""
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]

    # Expiry date: prioritize lines mentioning EXP / USE BEFORE
    exp_iso: str | None = None
    exp_conf = "Low"
    exp_frag = ""
    prioritized = [ln for ln in lines if re.search(r"EXP|USE\s+BEFORE|BEST\s+BEFORE", ln, re.I)]
    for candidate in prioritized + lines:
        exp_iso, exp_conf, exp_frag = normalize_expiry_date(candidate)
        if exp_iso:
            break

    # Batch number
    batch_no = ""
    m_batch = re.search(
        r"(?:B\.?\s*NO\.?|BATCH(?:\s*NO\.?)?|LOT)[:\s\-#]*([A-Z0-9\-]{3,14})",
        raw_text,
        re.I,
    )
    if m_batch:
        batch_no = m_batch.group(1).upper()

    # MRP & PTR
    mrp = None
    m_mrp = re.search(r"M\.?R\.?P\.?[:\sRs₹\.]*(\d+(?:\.\d{1,2})?)", raw_text, re.I)
    if m_mrp:
        mrp = float(m_mrp.group(1))

    ptr = None
    m_ptr = re.search(r"(?:P\.?T\.?R\.?|RATE)[:\sRs₹\.]*(\d+(?:\.\d{1,2})?)", raw_text, re.I)
    if m_ptr:
        ptr = float(m_ptr.group(1))
    elif mrp:
        ptr = round(mrp * 0.78, 2)

    qty = None
    m_qty = re.search(r"(?:QTY|STRIPS|PACKS)[:\s]*(\d{1,4})", raw_text, re.I)
    if m_qty:
        qty = int(m_qty.group(1))

    # Heuristic medicine name: first clean line that isn't metadata
    med_name = ""
    for ln in lines:
        if re.search(r"^(B\.?\s*NO|BATCH|EXP|MFG|M\.?R\.?P|P\.?T\.?R|QTY|LOT|INVOICE)", ln, re.I):
            continue
        if len(ln) >= 3:
            med_name = ln[:60]
            break

    return ParsedStrip(
        medicine_name=med_name,
        batch_no=batch_no,
        expiry_date=exp_iso,
        expiry_confidence=exp_conf,
        raw_expiry_text=exp_frag,
        mrp=mrp,
        purchase_rate=ptr,
        qty=qty,
        raw_text=raw_text,
        ocr_engine=ocr_engine,
    )


def _extract_with_gemini_vision(image_bytes: bytes, api_key: str) -> ParsedStrip | None:
    """Optional Gemini Vision extraction when the user supplies a GEMINI_API_KEY."""
    import base64

    b64 = base64.b64encode(image_bytes).decode("ascii")
    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": (
                            "Extract medicine label fields as strict JSON with keys: "
                            "medicine_name, batch_no, expiry_raw, mrp, purchase_rate, qty. "
                            "Use null if unreadable."
                        )
                    },
                    {"inline_data": {"mime_type": "image/png", "data": b64}},
                ]
            }
        ]
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        text_out = data["candidates"][0]["content"]["parts"][0]["text"]
        m_json = re.search(r"\{.*\}", text_out, re.S)
        if not m_json:
            return None
        parsed = json.loads(m_json.group(0))
        exp_iso, conf, frag = normalize_expiry_date(str(parsed.get("expiry_raw") or ""))
        return ParsedStrip(
            medicine_name=str(parsed.get("medicine_name") or ""),
            batch_no=str(parsed.get("batch_no") or ""),
            expiry_date=exp_iso,
            expiry_confidence=conf,
            raw_expiry_text=frag or str(parsed.get("expiry_raw") or ""),
            mrp=float(parsed["mrp"]) if parsed.get("mrp") is not None else None,
            purchase_rate=float(parsed["purchase_rate"]) if parsed.get("purchase_rate") is not None else None,
            qty=int(parsed["qty"]) if parsed.get("qty") is not None else None,
            raw_text=text_out,
            ocr_engine="gemini-vision",
        )
    except Exception:
        return None


def extract_from_image(
    image_bytes: bytes,
    preset_hint_text: str | None = None,
    gemini_api_key: str | None = None,
) -> ParsedStrip:
    """Run OCR on uploaded image bytes via Gemini Vision, local Tesseract, or fallback hint."""
    key = (gemini_api_key or os.environ.get("GEMINI_API_KEY", "")).strip()
    if key:
        gem_res = _extract_with_gemini_vision(image_bytes, key)
        if gem_res is not None:
            return gem_res

    if shutil.which("tesseract"):
        try:
            import pytesseract

            img = Image.open(io.BytesIO(image_bytes)).convert("L")
            txt = pytesseract.image_to_string(img)
            if txt.strip():
                return parse_label_text(txt, ocr_engine="tesseract-ocr")
        except Exception:
            pass

    if preset_hint_text:
        return parse_label_text(preset_hint_text, ocr_engine="demo-strip-ocr")

    return ParsedStrip(
        medicine_name="",
        batch_no="",
        expiry_date=None,
        expiry_confidence="Low",
        raw_expiry_text="",
        mrp=None,
        purchase_rate=None,
        qty=None,
        raw_text=(
            "Local Tesseract binary not detected and no Gemini API key provided. "
            "Confirm fields manually below or paste label text."
        ),
        ocr_engine="manual-confirm-required",
    )


def make_sample_strip_image(preset_name: str, ref_date: date | None = None) -> tuple[bytes, str]:
    """Generate a realistic sample medicine strip image (PNG bytes) + embedded OCR text for demos."""
    today = ref_date or date.today()
    d_near = today + timedelta(days=50)
    d_med = today + timedelta(days=110)

    presets: dict[str, dict[str, Any]] = {
        "Azithral 500mg (Near Expiry Foil)": {
            "lines": [
                "AZITHRAL 500mg Tablets",
                "Batch No: AZ9821",
                f"MFG: 04/2025   EXP: {d_near.strftime('%m/%y')}",
                "MRP Rs. 119.00  PTR Rs. 92.00",
                "QTY: 20",
            ],
            "bg": (235, 242, 245),
        },
        "Electral ORS Pack (Summer Slow-Mover)": {
            "lines": [
                "ELECTRAL ORS 21.8g",
                "B.No: OR8842",
                f"USE BEFORE: {d_near.strftime('%b %Y').upper()}",
                "MRP Rs. 22.00  RATE: 16.50",
                "QTY: 50",
            ],
            "bg": (247, 244, 228),
        },
        "Dolo 650 (Healthy Stock)": {
            "lines": [
                "DOLO-650 Paracetamol",
                "BATCH: DL9910",
                f"EXP {d_med.strftime('%m-%Y')}",
                "MRP Rs. 33.00  PTR Rs. 24.00",
                "QTY: 45",
            ],
            "bg": (238, 246, 238),
        },
    }
    spec = presets.get(preset_name, next(iter(presets.values())))
    raw_txt = "\n".join(spec["lines"])

    img = Image.new("RGB", (620, 260), color=spec["bg"])
    draw = ImageDraw.Draw(img)
    draw.rectangle([12, 12, 608, 248], outline=(70, 90, 100), width=3)
    font = ImageFont.load_default()
    y = 32
    for idx, line in enumerate(spec["lines"]):
        color = (15, 23, 42) if idx == 0 else (51, 65, 85)
        draw.text((32, y), line, fill=color, font=font)
        y += 38

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue(), raw_txt


@dataclass(frozen=True)
class ParsedInvoiceItem:
    medicine_name: str
    batch_no: str
    expiry_date: str
    qty: int
    purchase_rate: float
    schedule_type: str  # OTC | H
    confidence: str


@dataclass(frozen=True)
class ParsedInvoice:
    distributor_name: str
    invoice_no: str
    items: list[ParsedInvoiceItem]
    ocr_engine: str
    raw_text: str


def parse_invoice_text(raw_text: str, ocr_engine: str = "invoice-parser", ref_date: date | None = None) -> ParsedInvoice:
    """Parse a multi-line wholesale distributor bill into structured batch entries."""
    today = ref_date or date.today()
    fallback_exp = (today + timedelta(days=120)).isoformat()

    distributor_name = "Mahavir Pharma Distributors"
    invoice_no = f"INV-{today.strftime('%m%d')}"

    m_sup = re.search(r"(?:SUPPLIER|FROM|DISTRIBUTOR)[:\s]+([^\n|]+)", raw_text, re.I)
    if m_sup:
        distributor_name = m_sup.group(1).strip()

    m_inv = re.search(r"(?:INVOICE|BILL)\s*(?:NO\.?|#)?[:\s\-]+([A-Z0-9\-/]+)", raw_text, re.I)
    if m_inv:
        invoice_no = m_inv.group(1).strip().upper()

    items: list[ParsedInvoiceItem] = []
    for raw_ln in raw_text.splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        if re.match(r"^(SUPPLIER|FROM|DISTRIBUTOR|INVOICE|BILL|DATE|ITEM|SR\.?\s*NO|TOTAL|TAX)", ln, re.I):
            continue

        # Strip optional leading numbering like "1. " or "2) "
        ln_clean = re.sub(r"^\d+[\.\)]\s*", "", ln)

        # Pipe-delimited format: Medicine | Batch | Expiry | Qty | Rate | Type(optional)
        if "|" in ln_clean:
            parts = [p.strip() for p in ln_clean.split("|")]
            if len(parts) >= 4:
                med = parts[0]
                batch = parts[1].upper()
                exp_iso, conf, _ = normalize_expiry_date(parts[2])
                qty_m = re.search(r"\d+", parts[3])
                qty = int(qty_m.group(0)) if qty_m else 10
                ptr = 50.0
                if len(parts) >= 5:
                    ptr_m = re.search(r"\d+(?:\.\d{1,2})?", parts[4])
                    if ptr_m:
                        ptr = float(ptr_m.group(0))
                sched = "H" if (len(parts) >= 6 and "H" in parts[5].upper()) else "OTC"
                if med:
                    items.append(
                        ParsedInvoiceItem(
                            medicine_name=med,
                            batch_no=batch or "BATCH-01",
                            expiry_date=exp_iso or fallback_exp,
                            qty=max(1, qty),
                            purchase_rate=max(1.0, ptr),
                            schedule_type=sched,
                            confidence=conf,
                        )
                    )
                continue

        # Free-form whitespace invoice line: "Azithral 500mg   AZ9921   04/27   20   92.00"
        exp_iso, conf, exp_frag = normalize_expiry_date(ln_clean)
        if exp_iso and exp_frag:
            before_exp, _, after_exp = ln_clean.partition(exp_frag)
            # Last token before expiry is usually batch number
            tokens_before = before_exp.strip().split()
            if len(tokens_before) >= 2:
                batch = tokens_before[-1].upper()
                med = " ".join(tokens_before[:-1]).strip(" -")
            else:
                batch = "BATCH-01"
                med = before_exp.strip() or "Medicine"
            nums_after = re.findall(r"\d+(?:\.\d{1,2})?", after_exp)
            qty = int(float(nums_after[0])) if len(nums_after) >= 1 else 10
            ptr = float(nums_after[1]) if len(nums_after) >= 2 else 50.0
            sched = "H" if re.search(r"\b(RX|SCH\s*H)\b", after_exp, re.I) else "OTC"
            items.append(
                ParsedInvoiceItem(
                    medicine_name=med,
                    batch_no=batch,
                    expiry_date=exp_iso,
                    qty=max(1, qty),
                    purchase_rate=max(1.0, ptr),
                    schedule_type=sched,
                    confidence=conf,
                )
            )

    return ParsedInvoice(
        distributor_name=distributor_name,
        invoice_no=invoice_no,
        items=items,
        ocr_engine=ocr_engine,
        raw_text=raw_text,
    )


def _extract_invoice_with_gemini(image_bytes: bytes, api_key: str) -> ParsedInvoice | None:
    """Optional Gemini Vision extraction for multi-item wholesale invoices."""
    import base64

    b64 = base64.b64encode(image_bytes).decode("ascii")
    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": (
                            "Extract this wholesale pharmacy purchase bill as strict JSON with keys: "
                            "distributor_name, invoice_no, and items (list of objects with "
                            "medicine_name, batch_no, expiry_raw, qty, purchase_rate, schedule_type 'OTC' or 'H')."
                        )
                    },
                    {"inline_data": {"mime_type": "image/png", "data": b64}},
                ]
            }
        ]
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        text_out = data["candidates"][0]["content"]["parts"][0]["text"]
        m_json = re.search(r"\{.*\}", text_out, re.S)
        if not m_json:
            return None
        parsed = json.loads(m_json.group(0))
        fallback_exp = (date.today() + timedelta(days=120)).isoformat()
        items: list[ParsedInvoiceItem] = []
        for it in parsed.get("items", []):
            exp_iso, conf, _ = normalize_expiry_date(str(it.get("expiry_raw") or ""))
            items.append(
                ParsedInvoiceItem(
                    medicine_name=str(it.get("medicine_name") or "Unknown Medicine"),
                    batch_no=str(it.get("batch_no") or "BATCH-01").upper(),
                    expiry_date=exp_iso or fallback_exp,
                    qty=max(1, int(it.get("qty") or 10)),
                    purchase_rate=max(1.0, float(it.get("purchase_rate") or 50.0)),
                    schedule_type="H" if str(it.get("schedule_type", "OTC")).upper().startswith("H") else "OTC",
                    confidence=conf,
                )
            )
        return ParsedInvoice(
            distributor_name=str(parsed.get("distributor_name") or "Mahavir Pharma Distributors"),
            invoice_no=str(parsed.get("invoice_no") or "INV-SCAN"),
            items=items,
            ocr_engine="gemini-vision",
            raw_text=text_out,
        )
    except Exception:
        return None


def extract_invoice_from_image(
    image_bytes: bytes,
    preset_hint_text: str | None = None,
    gemini_api_key: str | None = None,
) -> ParsedInvoice:
    """Run multi-item OCR on a wholesale bill via Gemini Vision, Tesseract, or sample hint."""
    key = (gemini_api_key or os.environ.get("GEMINI_API_KEY", "")).strip()
    if key:
        gem = _extract_invoice_with_gemini(image_bytes, key)
        if gem is not None and gem.items:
            return gem

    if shutil.which("tesseract"):
        try:
            import pytesseract

            img = Image.open(io.BytesIO(image_bytes)).convert("L")
            txt = pytesseract.image_to_string(img)
            parsed = parse_invoice_text(txt, ocr_engine="tesseract-ocr")
            if parsed.items:
                return parsed
        except Exception:
            pass

    if preset_hint_text:
        return parse_invoice_text(preset_hint_text, ocr_engine="demo-invoice-ocr")

    return ParsedInvoice(
        distributor_name="Mahavir Pharma Distributors",
        invoice_no="",
        items=[],
        ocr_engine="manual-paste-needed",
        raw_text="",
    )


def make_sample_invoice_image(preset_name: str, ref_date: date | None = None) -> tuple[bytes, str]:
    """Generate a realistic sample wholesale purchase bill PNG + raw bill text."""
    today = ref_date or date.today()
    d_60 = (today + timedelta(days=60)).strftime("%m/%y")
    d_95 = (today + timedelta(days=95)).strftime("%m/%y")
    d_150 = (today + timedelta(days=150)).strftime("%m/%y")
    d_220 = (today + timedelta(days=220)).strftime("%m/%y")

    presets: dict[str, dict[str, Any]] = {
        "Mahavir Pharma — Monthly Restock (5 items)": {
            "header": [
                "SUPPLIER: Mahavir Pharma Distributors",
                "INVOICE NO: INV-24910",
            ],
            "rows": [
                f"1. Azithral 500mg | AZ9921 | EXP {d_60} | 20 | 92.00 | H",
                f"2. Pan-D Capsule | PD9945 | EXP {d_95} | 30 | 148.00 | H",
                f"3. Dolo 650 | DL9980 | EXP {d_220} | 50 | 24.00 | OTC",
                f"4. Benadryl Syrup 100ml | BN2201 | EXP {d_150} | 15 | 98.00 | OTC",
                f"5. Shelcal 500 | SC9104 | EXP {d_95} | 25 | 108.00 | OTC",
            ],
        },
        "Arogya Medisales — Seasonal Stock (4 items)": {
            "header": [
                "SUPPLIER: Arogya Medisales Pvt Ltd",
                "INVOICE NO: AM-5408",
            ],
            "rows": [
                f"1. Electral ORS 21.8g | OR9012 | EXP {d_60} | 40 | 16.50 | OTC",
                f"2. Allegra 120mg | AL8812 | EXP {d_95} | 20 | 184.00 | H",
                f"3. Limcee 500mg | LM8102 | EXP {d_220} | 45 | 18.50 | OTC",
                f"4. Glycomet-GP 1 | GL8420 | EXP {d_150} | 30 | 105.00 | H",
            ],
        },
    }
    spec = presets.get(preset_name, next(iter(presets.values())))
    raw_txt = "\n".join(spec["header"] + spec["rows"])

    img = Image.new("RGB", (760, 340), color=(248, 249, 251))
    draw = ImageDraw.Draw(img)
    draw.rectangle([12, 12, 748, 328], outline=(55, 65, 81), width=2)
    font = ImageFont.load_default()
    y = 28
    for line in spec["header"]:
        draw.text((28, y), line, fill=(17, 24, 39), font=font)
        y += 28
    draw.line([28, y + 4, 732, y + 4], fill=(156, 163, 175), width=2)
    y += 18
    draw.text((28, y), "ITEM                  | BATCH  | EXPIRY    | QTY | RATE  | TYPE", fill=(75, 85, 99), font=font)
    y += 28
    for line in spec["rows"]:
        draw.text((28, y), line, fill=(17, 24, 39), font=font)
        y += 32

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue(), raw_txt
