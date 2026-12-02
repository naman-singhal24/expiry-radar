# 🌿 ExpiryRadar

**🚀 Live App:** [https://expiry-radar-msj6fdjzybq9gzwuwxmtpq.streamlit.app/](https://expiry-radar-msj6fdjzybq9gzwuwxmtpq.streamlit.app/)

> **"We don't just track expiry dates. We predict which medicines will expire unsold and tell the shop what to do while cash can still be saved."**

ExpiryRadar is a calm, phone-and-desktop-friendly expiry-risk advisor built for small Indian pharmacies, medical stores, and primary health clinics (PHCs).

---

## Why This Exists
Existing billing tools (Marg, GoFrugal) are desktop-heavy and only say *"Batch X expires on 12 March."*
Small medical shops don't need another date table—they need the answer to:
**"Will all 40 strips sell before 12 March, and if not, what should I do today to save that money?"**

---

## Key Features
1. **Uncluttered Dark Bento Dashboard (`app.py`)**
   * Shows **Cash at Risk (`₹`)**, **Loss Avoided This Month (`₹`)**, **Smart Advice**, and the **Top 3 Urgent Actions** with 1-tap `Mark Returned ✓` / `Mark Transferred ✓` / `Moved to Expired Box ✓`.
2. **FEFO Multi-Batch Forecasting (`risk_engine.py`)**
   * Simulates **First-Expired, First-Out (FEFO)** consumption across multiple batches of the same medicine, uses **EWMA** over 3-minute weekly shelf counts (no per-sale POS entry required), and displays explicit confidence tags.
3. **Wholesale Bill Bulk Import & Strip OCR (`ocr_parser.py`)**
   * Snap or paste **1 distributor purchase bill** to import 5–25 medicines at once (with invoice # saved for return eligibility), or scan a single medicine strip (`EXP 03/27`, `USE BEFORE MAR 2027`) with mandatory 1-tap confirmation.
4. **Partner Medical Shop Transfer + Automated WhatsApp (`db.py`, `app.py`)**
   * For slow prescription (`Schedule H/H1`) items past return windows, matches a nearby partner pharmacy/clinic where that category moves fast and generates a ready-to-send `wa.me` WhatsApp message addressed to that owner.
5. **Distributor Return List & Seasonal Demand Alerts**
   * Generates WhatsApp-ready supplier return lists grouped by distributor + invoice #, and flags upcoming seasonal surges/drops (`Winter Cold Surge`, `Winter ORS Off-Season`).
6. **24-Week Chronological Backtest (`backtest.py`)**
   * Replays 6 months of synthetic pharmacy data without future leakage (`98.6%` early-catch recall `>=35d` before expiry, `10.0%` false alarm rate, `₹23,203` net saved vs `₹25,228` baseline loss at `seed=42`).

---

## Run Locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

Run tests:
```bash
python3 -m unittest discover -s tests -v
```

---

## Deploy Live in 2 Minutes (Streamlit Community Cloud)
1. Push this repo to a **public GitHub repository**.
2. Go to [share.streamlit.io](https://share.streamlit.io/) → **New app** → pick your repo, branch `main`, and main file `app.py` → click **Deploy**.
3. `packages.txt` installs `tesseract-ocr` automatically, and `db.py` auto-seeds 35 realistic synthetic Indian pharmacy medicines on startup so judges land directly on a live working dashboard.

---

## Disclaimer
ExpiryRadar is an inventory decision-support prototype pre-loaded with clearly labeled synthetic pharmacy data. It does not provide legal, tax/GST, or medical advice.
