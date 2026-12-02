"""ExpiryRadar — Sleek Dark-Mode Bento UI for Pharmacies & Hackathon Judges."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from urllib.parse import quote

import pandas as pd
import streamlit as st

from backtest import run_backtest
from db import (
    add_partner_shop,
    add_stock_entry,
    complete_batch_action,
    fetch_active_inventory,
    get_savings_summary,
    init_db,
    list_distributors,
    list_partner_shops,
    record_medicine_count,
    reset_demo_db,
)
from ocr_parser import (
    extract_from_image,
    extract_invoice_from_image,
    make_sample_invoice_image,
    make_sample_strip_image,
    parse_invoice_text,
)
from risk_engine import BatchRisk, get_seasonal_alerts, score_inventory

st.set_page_config(
    page_title="ExpiryRadar — Smart Pharmacy Expiry Advisor",
    page_icon="🌿",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Dark-mode Bento + Glassmorphic Dock Design System (high contrast on every input)
st.markdown(
    """
    <style>
    .stApp {
        background-color: #0B0C0F !important;
        color: #F3F4F6 !important;
    }
    .block-container {
        max-width: 1160px !important;
        padding-top: 1.4rem !important;
        padding-bottom: 3rem !important;
        padding-left: 1.6rem !important;
        padding-right: 1.6rem !important;
    }
    #MainMenu, footer, header[data-testid="stHeader"] { visibility: hidden; height: 0; }

    /* Force crisp readable text & dark backgrounds on ALL form widgets */
    textarea, input, [data-testid="stTextArea"] textarea, [data-testid="stTextInput"] input,
    [data-testid="stNumberInput"] input, [data-testid="stDateInput"] input {
        background-color: #1B1E26 !important;
        color: #F9FAFB !important;
        -webkit-text-fill-color: #F9FAFB !important;
        border: 1px solid rgba(255, 255, 255, 0.14) !important;
        border-radius: 12px !important;
    }
    [data-baseweb="select"] > div {
        background-color: #1B1E26 !important;
        color: #F9FAFB !important;
        border: 1px solid rgba(255, 255, 255, 0.14) !important;
        border-radius: 12px !important;
    }
    [data-baseweb="select"] span, [data-baseweb="select"] input {
        color: #F9FAFB !important;
        -webkit-text-fill-color: #F9FAFB !important;
    }
    [data-testid="stExpander"] {
        background-color: #151820 !important;
        border: 1px solid rgba(255, 255, 255, 0.10) !important;
        border-radius: 16px !important;
    }
    [data-testid="stExpander"] summary, [data-testid="stExpander"] summary p {
        color: #F3F4F6 !important;
        font-weight: 600 !important;
    }

    /* Main dark floating shell */
    .st-key-app_shell {
        background: #12141A;
        border-radius: 30px;
        padding: 24px 26px 26px 26px;
        box-shadow: 0 24px 60px rgba(0, 0, 0, 0.55);
        border: 1px solid rgba(255, 255, 255, 0.08);
    }

    /* Top Nav Pill Bar */
    .brand-title {
        font-size: 1.08rem; font-weight: 700; color: #F9FAFB;
        display: flex; align-items: center; gap: 8px; padding-top: 6px;
    }
    .st-key-nav_pills {
        background: #1A1D24;
        padding: 5px;
        border-radius: 999px;
        border: 1px solid rgba(255, 255, 255, 0.08);
        gap: 4px !important;
    }
    .st-key-nav_pills button {
        border-radius: 999px !important;
        border: none !important;
        font-size: 0.84rem !important;
        font-weight: 600 !important;
        padding: 7px 14px !important;
        min-height: 36px !important;
        box-shadow: none !important;
    }
    .st-key-pill_idle_home button,
    .st-key-pill_idle_count button,
    .st-key-pill_idle_add button,
    .st-key-pill_idle_tips button {
        background: transparent !important;
        color: #9CA3AF !important;
    }
    .st-key-pill_idle_home button:hover,
    .st-key-pill_idle_count button:hover,
    .st-key-pill_idle_add button:hover,
    .st-key-pill_idle_tips button:hover {
        background: #252932 !important;
        color: #F9FAFB !important;
    }
    .st-key-pill_active button {
        background: #F9FAFB !important;
        color: #0B0C0F !important;
    }

    .status-chip {
        display: inline-block;
        background: #1A1D24;
        border: 1px solid rgba(255, 255, 255, 0.09);
        color: #D1D5DB;
        font-size: 0.80rem;
        font-weight: 600;
        padding: 7px 14px;
        border-radius: 999px;
        float: right;
        margin-top: 2px;
    }

    /* Page Greeting */
    .hero-h1 {
        font-size: 2.05rem; font-weight: 600; color: #F9FAFB;
        letter-spacing: -0.025em; margin: 14px 0 4px 0; line-height: 1.15;
    }
    .hero-p {
        font-size: 0.94rem; color: #9CA3AF; margin-bottom: 20px; line-height: 1.45;
    }
    .hero-p strong { color: #F3F4F6; }

    /* Bento Cards (Top Row) */
    .bento-card {
        background: #181B22;
        border-radius: 22px;
        padding: 20px 20px 18px 20px;
        border: 1px solid rgba(255, 255, 255, 0.08);
        min-height: 174px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
    }
    .bento-gradient {
        background: radial-gradient(circle at 85% 20%, rgba(224, 122, 95, 0.34), transparent 55%),
                    radial-gradient(circle at 18% 85%, rgba(96, 165, 250, 0.28), transparent 60%),
                    linear-gradient(135deg, #1F2532 0%, #242228 52%, #29211E 100%);
        border: 1px solid rgba(255, 255, 255, 0.14);
        color: #F9FAFB;
    }
    .bento-top {
        display: flex; justify-content: space-between; align-items: center;
    }
    .bento-icon {
        width: 34px; height: 34px; border-radius: 999px;
        background: rgba(255, 255, 255, 0.09);
        border: 1px solid rgba(255, 255, 255, 0.12);
        display: inline-flex; align-items: center; justify-content: center;
        font-size: 0.95rem; color: #F9FAFB;
    }
    .bento-arrow-dark {
        width: 32px; height: 32px; border-radius: 999px;
        background: rgba(255, 255, 255, 0.10); color: #F9FAFB;
        display: inline-flex; align-items: center; justify-content: center;
        font-size: 0.85rem; font-weight: 700;
    }
    .bento-arrow-light {
        width: 32px; height: 32px; border-radius: 999px;
        background: #F9FAFB; color: #0B0C0F;
        display: inline-flex; align-items: center; justify-content: center;
        font-size: 0.85rem; font-weight: 700;
    }
    .bento-title {
        font-size: 0.95rem; font-weight: 600; color: #F9FAFB; margin-top: 12px;
    }
    .bento-sub {
        font-size: 0.78rem; color: #9CA3AF; margin-top: 2px;
    }
    .bento-gradient .bento-sub { color: #E5E7EB; }
    .bento-bottom {
        display: flex; justify-content: space-between; align-items: flex-end; margin-top: 14px;
    }
    .bento-num {
        font-size: 2.05rem; font-weight: 500; color: #F9FAFB;
        letter-spacing: -0.03em; line-height: 1;
    }
    .bento-unit { font-size: 0.82rem; color: #9CA3AF; font-weight: 500; margin-left: 4px; }

    /* Bottom Action Plan Dock */
    .st-key-dark_dock {
        background: #0D0F14;
        border: 1px solid rgba(255, 255, 255, 0.07);
        border-radius: 26px;
        padding: 22px 22px 20px 22px;
        margin-top: 16px;
    }
    .dock-header {
        font-size: 1.25rem; font-weight: 600; color: #F9FAFB; margin-bottom: 2px;
    }
    .dock-sub {
        font-size: 0.83rem; color: #9CA3AF; margin-bottom: 16px;
    }

    /* Glassmorphic Action Cards inside Dock */
    .glass-card {
        border-radius: 20px;
        padding: 18px 16px 14px 16px;
        border: 1px solid rgba(255, 255, 255, 0.10);
        min-height: 158px;
        display: flex; flex-direction: column; justify-content: space-between;
        margin-bottom: 10px;
    }
    .glass-red {
        background: radial-gradient(circle at 85% 85%, rgba(224, 122, 95, 0.30), transparent 65%),
                    #171A21;
    }
    .glass-yellow {
        background: radial-gradient(circle at 85% 85%, rgba(251, 191, 36, 0.22), transparent 65%),
                    #171A21;
    }
    .glass-green {
        background: radial-gradient(circle at 85% 85%, rgba(74, 222, 128, 0.20), transparent 65%),
                    #171A21;
    }
    .glass-expired {
        background: radial-gradient(circle at 85% 85%, rgba(148, 163, 184, 0.22), transparent 65%),
                    #171A21;
    }
    .glass-tag {
        font-size: 0.72rem; font-weight: 600; color: #E5E7EB;
        background: rgba(255, 255, 255, 0.09); padding: 3px 9px; border-radius: 999px;
        display: inline-block;
    }
    .glass-med { font-size: 1.02rem; font-weight: 600; color: #F9FAFB; margin-top: 10px; }
    .glass-hint { font-size: 0.80rem; color: #D1D5DB; margin-top: 4px; line-height: 1.35; }
    .glass-val { font-size: 1.55rem; font-weight: 500; color: #F9FAFB; margin-top: 10px; letter-spacing: -0.02em; }
    .glass-bar {
        width: 100%; height: 4px; background: rgba(255, 255, 255, 0.12);
        border-radius: 999px; margin-top: 8px; overflow: hidden;
    }
    .glass-fill { height: 100%; border-radius: 999px; }

    .st-key-dark_dock button, .st-key-dark_dock a[data-testid="stLinkButton"] {
        background: #222631 !important;
        color: #F9FAFB !important;
        border: 1px solid rgba(255, 255, 255, 0.14) !important;
        border-radius: 12px !important;
        font-size: 0.82rem !important;
        font-weight: 600 !important;
    }
    .st-key-dark_dock button:hover, .st-key-dark_dock a[data-testid="stLinkButton"]:hover {
        background: #2C3140 !important;
        border-color: rgba(255, 255, 255, 0.25) !important;
    }

    /* Dark secondary page card */
    .st-key-subpage_card {
        background: #181B22;
        border-radius: 22px;
        padding: 22px;
        border: 1px solid rgba(255, 255, 255, 0.08);
        margin-top: 8px;
    }
    .st-key-subpage_card button {
        background: #232732 !important;
        color: #F9FAFB !important;
        border: 1px solid rgba(255, 255, 255, 0.14) !important;
        border-radius: 12px !important;
        font-weight: 600 !important;
    }

    /* Mobile responsive adjustments */
    @media (max-width: 768px) {
        .block-container {
            max-width: 480px !important;
            padding: 0.7rem !important;
        }
        .st-key-app_shell { padding: 16px 14px 18px 14px; border-radius: 22px; }
        .st-key-dark_dock { padding: 16px 14px; border-radius: 22px; }
        .hero-h1 { font-size: 1.55rem; }
        .status-chip { display: none; }
        .bento-card { min-height: 140px; margin-bottom: 10px; }
        .st-key-nav_pills { flex-wrap: wrap !important; border-radius: 18px !important; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

init_db(seed_if_empty=True)

if "page" not in st.session_state:
    st.session_state.page = "home"


def _inr(val: float) -> str:
    return f"₹{val:,.0f}"


def _greeting() -> str:
    hr = datetime.now().hour
    if hr < 12:
        return "Good morning"
    if hr < 17:
        return "Good afternoon"
    return "Good evening"


def _plain_action(r: BatchRisk) -> str:
    if r.bucket == "EXPIRED":
        return f"Put in Expired Box & return to {r.distributor_name}" if r.new_status_on_done == "returned" else "Move to 'Expired – Not for Sale' Box"
    if "Return" in r.primary_action:
        return f"Return to {r.distributor_name}"
    if "Discount" in r.primary_action:
        return "Front-counter 15–20% discount"
    if "Transfer" in r.primary_action:
        return f"Transfer to {r.partner_shop_name or 'partner medical shop'}"
    return "Move older batch to shelf front"


def _done_label(r: BatchRisk) -> str:
    if r.bucket == "EXPIRED":
        return "Moved to Expired Box ✓"
    if "Return" in r.primary_action:
        return "Mark Returned ✓"
    if "Discount" in r.primary_action:
        return "Mark Cleared ✓"
    if "Transfer" in r.primary_action:
        return "Mark Transferred ✓"
    return "Done ✓"


def _build_whatsapp_text(items: list[BatchRisk], distributor: str) -> str:
    lines = [f"Namaste {distributor},", "Requesting credit note / pickup for near-expiry stock:", ""]
    total = 0.0
    for idx, r in enumerate(items, start=1):
        units = r.qty_remaining if r.bucket == "EXPIRED" else max(1, r.projected_unsold)
        val = round(units * r.purchase_rate, 2)
        total += val
        inv = f" | Bill {r.invoice_no}" if r.invoice_no else ""
        lines.append(f"{idx}. {r.medicine_name} (Batch {r.batch_no}, Exp {r.expiry_date}) — {units} {r.unit}s{inv} (~₹{val:,.0f})")
    lines.extend(["", f"Total estimated credit: ₹{total:,.0f}"])
    return "\n".join(lines)


def _build_partner_whatsapp_text(r: BatchRisk, partner: dict) -> str:
    units = max(1, r.projected_unsold)
    offer_rate = round(r.purchase_rate * 0.92, 2)
    total_val = round(units * offer_rate, 2)
    owner = partner.get("owner_name") or "ji"
    shop = partner.get("shop_name") or "your medical store"
    return (
        f"Namaste {owner} ji ({shop}),\n\n"
        f"I have {units} {r.unit}s of {r.medicine_name} (Batch {r.batch_no}, Exp {r.expiry_date}) "
        f"that moves slowly at my counter. Would you like to take it for your store?\n"
        f"Rate: ₹{offer_rate:,.0f}/{r.unit} (Total ₹{total_val:,.0f}, ~8% below purchase cost).\n\n"
        f"Let me know and I will send it over with the transfer bill. Thank you!"
    )


def _wa_link(phone: str, message: str) -> str:
    digits = "".join(ch for ch in str(phone) if ch.isdigit())
    if len(digits) == 10:
        digits = "91" + digits
    return f"https://wa.me/{digits}?text={quote(message)}" if digits else ""


# Load live inventory & risk scores
batches, counts_by_med = fetch_active_inventory()
partners = list_partner_shops()
risks = score_inventory(batches, counts_by_med, partners=partners)
seasonal_alerts = get_seasonal_alerts(risks)
savings = get_savings_summary()

expired_items = [r for r in risks if r.bucket == "EXPIRED"]
red_items = [r for r in risks if r.bucket == "RED"]
yellow_items = [r for r in risks if r.bucket == "YELLOW"]
green_items = [r for r in risks if r.bucket == "GREEN"]
urgent_items = expired_items + red_items

at_risk_inr = sum(r.projected_loss_inr for r in urgent_items)
watch_inr = sum(r.stock_cost_inr for r in yellow_items)
total_meds = len({r.medicine_id for r in risks})

# ---------------------------------------------------------------------------
# OUTER DARK FLOATING SHELL
# ---------------------------------------------------------------------------
with st.container(key="app_shell"):
    # Top Bar: Brand | Floating Pill Nav | Live Status Chip
    nav_l, nav_c, nav_r = st.columns([1.2, 2.5, 1.1])
    with nav_l:
        st.markdown('<div class="brand-title">🌿 ExpiryRadar</div>', unsafe_allow_html=True)
    with nav_c:
        with st.container(key="nav_pills", horizontal=True, wrap=True):
            nav_items = [
                ("home", "Dashboard"),
                ("count", "Shelf Check"),
                ("add", "Add Stock"),
                ("tips", "Proof & Tips"),
            ]
            for pg, label in nav_items:
                pill_key = "pill_active" if st.session_state.page == pg else f"pill_idle_{pg}"
                with st.container(key=pill_key):
                    if st.button(label, key=f"nav_{pg}", width="stretch"):
                        st.session_state.page = pg
                        st.rerun()
    with nav_r:
        st.markdown(f'<div class="status-chip">🟢 {total_meds} Medicines · Live</div>', unsafe_allow_html=True)

    page = st.session_state.page

    # =======================================================================
    # PAGE 1: DASHBOARD (DARK BENTO + GLASS ACTION DOCK)
    # =======================================================================
    if page == "home":
        st.markdown(f'<div class="hero-h1">{_greeting()}, Pharmacy Owner</div>', unsafe_allow_html=True)
        st.markdown(
            f'<div class="hero-p">We predict which medicines will expire unsold before it happens. '
            f'Today you have <strong>{len(urgent_items)} urgent items</strong> to act on and <strong>{len(green_items)} batches</strong> moving safely.</div>',
            unsafe_allow_html=True,
        )

        b1, b2, b3 = st.columns([1.25, 1.0, 1.0], gap="medium")

        top_item = urgent_items[0] if urgent_items else None
        insight_msg = (
            f"Handle <strong>{top_item.medicine_name}</strong> first — {_plain_action(top_item)} to protect <strong>{_inr(top_item.projected_loss_inr)}</strong>."
            if top_item
            else "All batches are moving at healthy speeds. Nothing is at risk right now."
        )
        season_line = (
            f"<div style='margin-top:8px; font-size:0.76rem; color:#FDE68A;'>🌤 {seasonal_alerts[0].headline}</div>"
            if seasonal_alerts
            else ""
        )

        with b1:
            st.markdown(
                f"""
                <div class="bento-card bento-gradient">
                    <div class="bento-top">
                        <div class="bento-icon">✦</div>
                        <div class="bento-arrow-light">↗</div>
                    </div>
                    <div>
                        <div class="bento-title">Smart Advice</div>
                        <div class="bento-sub" style="font-size:0.86rem; margin-top:6px; line-height:1.45;">
                            {insight_msg}
                            {season_line}
                        </div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        with b2:
            st.markdown(
                f"""
                <div class="bento-card">
                    <div class="bento-top">
                        <div class="bento-icon">⚠</div>
                        <div class="bento-arrow-dark">↗</div>
                    </div>
                    <div>
                        <div class="bento-title">Cash at Risk</div>
                        <div class="bento-sub">{len(urgent_items)} urgent · {len(yellow_items)} watch ({_inr(watch_inr)})</div>
                    </div>
                    <div class="bento-bottom">
                        <div><span class="bento-num">{_inr(at_risk_inr)}</span><span class="bento-unit">unsold est.</span></div>
                        <svg width="74" height="26" viewBox="0 0 74 26" fill="none">
                            <path d="M2 20 C14 20, 18 8, 28 12 C38 16, 44 4, 54 9 C62 13, 66 5, 72 6" stroke="#E07A5F" stroke-width="2" stroke-linecap="round"/>
                        </svg>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        with b3:
            st.markdown(
                f"""
                <div class="bento-card">
                    <div class="bento-top">
                        <div class="bento-icon">✓</div>
                        <div class="bento-arrow-dark">↗</div>
                    </div>
                    <div>
                        <div class="bento-title">Loss Avoided</div>
                        <div class="bento-sub">Recovered this month</div>
                    </div>
                    <div class="bento-bottom">
                        <div><span class="bento-num">{_inr(savings['month_recovered_inr'])}</span><span class="bento-unit">/ mo</span></div>
                        <svg width="74" height="26" viewBox="0 0 74 26" fill="none">
                            <circle cx="8" cy="18" r="2.5" fill="#4ADE80"/>
                            <circle cx="20" cy="14" r="2.5" fill="#4ADE80"/>
                            <circle cx="32" cy="16" r="2.5" fill="#4ADE80"/>
                            <circle cx="44" cy="10" r="2.5" fill="#4ADE80"/>
                            <circle cx="56" cy="8" r="2.5" fill="#4ADE80"/>
                            <circle cx="68" cy="5" r="3" fill="#F9FAFB"/>
                        </svg>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        # Bottom Action Plan Dock
        with st.container(key="dark_dock"):
            st.markdown('<div class="dock-header">Today\'s Action Plan</div>', unsafe_allow_html=True)
            st.markdown(
                '<div class="dock-sub">Top 3 items to save before expiry. Tap done after handling.</div>',
                unsafe_allow_html=True,
            )

            top3 = urgent_items[:3]
            if not top3:
                st.success("Zero urgent actions left today!")
            else:
                cols = st.columns(len(top3), gap="medium")
                for col, r in zip(cols, top3):
                    with col:
                        if r.bucket == "EXPIRED":
                            cls, fill_col, pct = "glass-expired", "#94A3B8", 100
                            tag = f"Expired {abs(r.days_left)}d ago"
                        else:
                            cls, fill_col = "glass-red", "#E07A5F"
                            pct = min(100, max(25, round((r.projected_unsold / max(1, r.qty_remaining)) * 100)))
                            tag = f"{r.days_left} days left"

                        st.markdown(
                            f"""
                            <div class="glass-card {cls}">
                                <div>
                                    <span class="glass-tag">{tag}</span>
                                    <div class="glass-med">{r.medicine_name}</div>
                                    <div class="glass-hint">{_plain_action(r)}</div>
                                </div>
                                <div>
                                    <div class="glass-val">{_inr(r.projected_loss_inr)} <span style="font-size:0.78rem; color:#9CA3AF;">({r.projected_unsold} {r.unit}s)</span></div>
                                    <div class="glass-bar"><div class="glass-fill" style="width:{pct}%; background:{fill_col};"></div></div>
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                        if st.button(_done_label(r), key=f"dock_done_{r.batch_id}", width="stretch"):
                            complete_batch_action(
                                batch_id=r.batch_id,
                                action_type=r.primary_action,
                                action_note=r.action_detail,
                                estimated_saved_inr=r.projected_loss_inr,
                                actual_recovered_inr=r.estimated_recovery_inr,
                                new_batch_status=r.new_status_on_done,
                            )
                            st.toast(f"Saved {_inr(r.estimated_recovery_inr)} on {r.medicine_name}!")
                            st.rerun()

            # Clean action drawers inside the dock
            d1, d2, d3 = st.columns(3, gap="medium")
            with d1:
                with st.expander(f"View all {len(urgent_items) + len(yellow_items)} flagged items"):
                    for r in (urgent_items + yellow_items):
                        c_txt, c_btn = st.columns([2.3, 1.0])
                        with c_txt:
                            dot = "⚫" if r.bucket == "EXPIRED" else ("🔴" if r.bucket == "RED" else "🟡")
                            st.markdown(f"**{dot} {r.medicine_name}** · {_inr(r.projected_loss_inr)} · {r.days_left}d")
                            st.caption(_plain_action(r))
                        with c_btn:
                            if st.button("Done ✓", key=f"exp_done_{r.batch_id}", width="stretch"):
                                complete_batch_action(
                                    batch_id=r.batch_id,
                                    action_type=r.primary_action,
                                    action_note=r.action_detail,
                                    estimated_saved_inr=r.projected_loss_inr,
                                    actual_recovered_inr=r.estimated_recovery_inr,
                                    new_batch_status=r.new_status_on_done,
                                )
                                st.rerun()
            with d2:
                return_items = [r for r in urgent_items if "Return" in r.primary_action]
                with st.expander(f"Distributor Return ({len(return_items)})"):
                    if not return_items:
                        st.caption("No distributor returns queued right now.")
                    else:
                        dists = sorted({r.distributor_name for r in return_items})
                        chosen_dist = st.selectbox("Supplier", dists, key="wa_sup")
                        dist_rows = [r for r in return_items if r.distributor_name == chosen_dist]
                        st.text_area("Copy & send:", value=_build_whatsapp_text(dist_rows, chosen_dist), height=150)
            with d3:
                transfer_candidates = [r for r in risks if r.bucket in ("RED", "YELLOW") and r.projected_unsold > 0]
                recommended_transfers = [r for r in transfer_candidates if "Transfer" in r.primary_action]
                with st.expander(f"🤝 Partner Shop Transfer ({len(recommended_transfers)})"):
                    if not transfer_candidates or not partners:
                        st.caption("No surplus medicines need partner transfer right now.")
                    else:
                        ordered_t = recommended_transfers + [r for r in transfer_candidates if r not in recommended_transfers]
                        med_labels = {
                            f"{r.medicine_name} ({r.projected_unsold} {r.unit}s · {r.days_left}d)": r
                            for r in ordered_t
                        }
                        chosen_med_lbl = st.selectbox("Medicine to transfer", list(med_labels.keys()), key="tr_med")
                        sel_med = med_labels[chosen_med_lbl]

                        partner_labels = {f"{p['shop_name']} ({p['owner_name']})": p for p in partners}
                        default_p_idx = 0
                        for idx_p, p in enumerate(partners):
                            if p["shop_name"] == sel_med.partner_shop_name:
                                default_p_idx = idx_p
                                break
                        chosen_p_lbl = st.selectbox("Partner medical shop", list(partner_labels.keys()), index=default_p_idx, key="tr_shop")
                        sel_partner = partner_labels[chosen_p_lbl]

                        st.caption(f"📍 {sel_partner['area']} · 📞 {sel_partner['phone']}")
                        wa_msg = _build_partner_whatsapp_text(sel_med, sel_partner)
                        edited_msg = st.text_area("Auto-generated WhatsApp message:", value=wa_msg, height=155, key=f"tr_msg_{sel_med.batch_id}_{sel_partner['id']}")
                        wa_url = _wa_link(sel_partner["phone"], edited_msg)
                        b_wa, b_tr = st.columns(2)
                        with b_wa:
                            if wa_url:
                                st.link_button("Send WhatsApp ↗", wa_url, width="stretch")
                        with b_tr:
                            if st.button("Mark Transferred ✓", key=f"tr_done_{sel_med.batch_id}", width="stretch"):
                                complete_batch_action(
                                    batch_id=sel_med.batch_id,
                                    action_type="Partner Shop Transfer",
                                    action_note=f"Transferred to {sel_partner['shop_name']} ({sel_partner['owner_name']})",
                                    estimated_saved_inr=sel_med.projected_loss_inr,
                                    actual_recovered_inr=round(max(1, sel_med.projected_unsold) * sel_med.purchase_rate * 0.92, 2),
                                    new_batch_status="transferred",
                                )
                                st.toast(f"Transferred {sel_med.medicine_name} to {sel_partner['shop_name']}!")
                                st.rerun()

                    st.divider()
                    with st.popover("＋ Add nearby partner shop"):
                        p_shop = st.text_input("Medical shop name", placeholder="e.g. Balaji Medicals", key="new_p_shop")
                        p_owner = st.text_input("Owner name", placeholder="e.g. Mahesh Gupta", key="new_p_owner")
                        p_phone = st.text_input("WhatsApp number", placeholder="+91 98...", key="new_p_phone")
                        p_area = st.text_input("Area / Distance", placeholder="1.5 km · Main Market", key="new_p_area")
                        if st.button("Save Partner Shop", key="save_partner_btn", width="stretch"):
                            if p_shop.strip() and p_owner.strip() and p_phone.strip():
                                add_partner_shop(shop_name=p_shop, owner_name=p_owner, phone=p_phone, area=p_area)
                                st.success(f"Added {p_shop}!")
                                st.rerun()
                            else:
                                st.error("Enter shop name, owner, and WhatsApp number.")

    # =======================================================================
    # PAGE 2: SHELF CHECK (3-MIN WEEKLY COUNT)
    # =======================================================================
    elif page == "count":
        st.markdown('<div class="hero-h1">Weekly Shelf Check</div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="hero-p">Count your shelf once a week instead of logging every sale. We calculate your selling speed automatically.</div>',
            unsafe_allow_html=True,
        )
        with st.container(key="subpage_card"):
            search_q = st.text_input("Search", placeholder="Search medicine name (e.g. Azithral, Dolo)...", label_visibility="collapsed")
            med_groups: dict[int, list[BatchRisk]] = {}
            for r in risks:
                med_groups.setdefault(r.medicine_id, []).append(r)

            rank = {"EXPIRED": 0, "RED": 1, "YELLOW": 2, "GREEN": 3}
            ordered = sorted(med_groups.items(), key=lambda kv: (min(rank[x.bucket] for x in kv[1]), kv[1][0].medicine_name))

            shown = 0
            for med_id, items in ordered:
                med_name = items[0].medicine_name
                if search_q and search_q.lower() not in med_name.lower():
                    continue
                shown += 1
                if not search_q and shown > 10:
                    continue

                total_q = sum(x.qty_remaining for x in items)
                worst = min(items, key=lambda x: rank[x.bucket])
                dot = {"EXPIRED": "⚫", "RED": "🔴", "YELLOW": "🟡", "GREEN": "🟢"}[worst.bucket]

                cl, cm, cr = st.columns([2.5, 1.2, 0.9])
                with cl:
                    st.markdown(f"**{dot} {med_name}**")
                    st.caption(f"Last recorded: {total_q} {items[0].unit}s")
                with cm:
                    new_q = st.number_input("Count", min_value=0, max_value=5000, value=total_q, step=1, key=f"c_{med_id}", label_visibility="collapsed")
                with cr:
                    if st.button("Save", key=f"sc_{med_id}", width="stretch"):
                        record_medicine_count(med_id, int(new_q))
                        st.toast(f"Saved {med_name}: {new_q} {items[0].unit}s")
                        st.rerun()
                st.divider()

            if not search_q and len(ordered) > 10:
                st.caption(f"Showing top 10 priority items out of {len(ordered)}. Use search above for any medicine.")

    # =======================================================================
    # PAGE 3: ADD STOCK / SCAN STRIP
    # =======================================================================
    elif page == "add":
        st.markdown('<div class="hero-h1">Add New Stock</div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="hero-p">Scan a strip photo to auto-read the expiry date, or type details manually in 10 seconds.</div>',
            unsafe_allow_html=True,
        )
        with st.container(key="subpage_card"):
            mode = st.radio(
                "Method",
                ["🧾 Wholesale Bill (Bulk)", "📷 Scan Strip Photo", "✍️ Type Manually"],
                horizontal=True,
                label_visibility="collapsed",
            )

            if mode.startswith("🧾"):
                st.caption("Upload or test 1 distributor bill to import 5–25 medicines at once (with invoice # saved for easy returns).")
                bill_preset = st.selectbox(
                    "Try a sample wholesale purchase bill:",
                    [
                        "-- Pick a sample wholesale bill --",
                        "Mahavir Pharma — Monthly Restock (5 items)",
                        "Arogya Medisales — Seasonal Stock (4 items)",
                    ],
                )
                bill_upload = st.file_uploader("Or upload a purchase bill photo", type=["png", "jpg", "jpeg"], key="bill_up")
                pasted_bill = st.text_area(
                    "Or paste bill lines (optional — e.g. `Azithral 500mg | AZ9921 | EXP 04/27 | 20 | 92.00 | H`):",
                    height=90,
                    key="bill_paste",
                )

                b_bytes, b_hint = None, None
                if bill_upload is not None:
                    b_bytes = bill_upload.read()
                elif bill_preset != "-- Pick a sample wholesale bill --":
                    b_bytes, b_hint = make_sample_invoice_image(bill_preset)

                parsed_inv = None
                if b_bytes is not None:
                    st.image(b_bytes, width=560)
                    parsed_inv = extract_invoice_from_image(
                        b_bytes,
                        preset_hint_text=b_hint,
                        gemini_api_key=st.session_state.get("gemini_key", ""),
                    )
                elif pasted_bill.strip():
                    parsed_inv = parse_invoice_text(pasted_bill, ocr_engine="pasted-bill-text")

                if parsed_inv is not None:
                    if not parsed_inv.items:
                        st.warning("Could not detect line items automatically — paste lines in `Name | Batch | EXP MM/YY | Qty | Rate` format above.")
                    else:
                        st.success(f"Found **{len(parsed_inv.items)} medicines** from `{parsed_inv.ocr_engine}` — review and click Import below.")
                        col_d1, col_d2 = st.columns(2)
                        with col_d1:
                            dist_options = [d["name"] for d in list_distributors()]
                            if parsed_inv.distributor_name not in dist_options:
                                dist_options.insert(0, parsed_inv.distributor_name)
                            inv_dist = st.selectbox("Supplier", dist_options, index=dist_options.index(parsed_inv.distributor_name), key="inv_dist")
                        with col_d2:
                            inv_no = st.text_input("Invoice / Bill No.", value=parsed_inv.invoice_no, key="inv_no")

                        inv_df = pd.DataFrame(
                            [
                                {
                                    "Import": True,
                                    "Medicine": it.medicine_name,
                                    "Batch": it.batch_no,
                                    "Expiry": it.expiry_date,
                                    "Qty": it.qty,
                                    "Cost (₹)": it.purchase_rate,
                                    "Type": it.schedule_type,
                                }
                                for it in parsed_inv.items
                            ]
                        )
                        edited_df = st.data_editor(
                            inv_df,
                            width="stretch",
                            hide_index=True,
                            key="inv_editor",
                        )
                        if st.button("Import All Selected Items ✓", key="import_bill_btn", width="stretch"):
                            imported = 0
                            for _, row in edited_df.iterrows():
                                if bool(row.get("Import", True)) and str(row.get("Medicine", "")).strip():
                                    add_stock_entry(
                                        medicine_name=str(row["Medicine"]).strip(),
                                        batch_no=str(row["Batch"]).strip() or "BATCH-01",
                                        expiry_date=str(row["Expiry"]).strip(),
                                        qty=max(1, int(row["Qty"])),
                                        purchase_rate=max(1.0, float(row["Cost (₹)"])),
                                        distributor_name=inv_dist,
                                        invoice_no=inv_no,
                                        schedule_type="H" if str(row["Type"]).upper().startswith("H") else "OTC",
                                    )
                                    imported += 1
                            st.toast(f"Imported {imported} medicines from {inv_no}!")
                            st.session_state.page = "home"
                            st.rerun()

            elif mode.startswith("📷"):
                sample_choice = st.selectbox(
                    "Try a sample strip right now:",
                    [
                        "-- Pick a sample strip --",
                        "Azithral 500mg (Near Expiry Foil)",
                        "Electral ORS Pack (Summer Slow-Mover)",
                        "Dolo 650 (Healthy Stock)",
                    ],
                )
                uploaded = st.file_uploader("Or upload your own strip photo", type=["png", "jpg", "jpeg"])

                img_bytes, hint_text = None, None
                if uploaded is not None:
                    img_bytes = uploaded.read()
                elif sample_choice != "-- Pick a sample strip --":
                    img_bytes, hint_text = make_sample_strip_image(sample_choice)

                if img_bytes is not None:
                    st.image(img_bytes, width=420)
                    parsed = extract_from_image(img_bytes, preset_hint_text=hint_text, gemini_api_key=st.session_state.get("gemini_key", ""))
                    if parsed.expiry_confidence == "High":
                        st.success("Expiry date read clearly — confirm and save below.")
                    else:
                        st.warning("Please verify the expiry date below before saving.")

                    with st.form("confirm_scan"):
                        f_med = st.text_input("Medicine name", value=parsed.medicine_name)
                        c1, c2 = st.columns(2)
                        with c1:
                            default_exp = date.fromisoformat(parsed.expiry_date) if parsed.expiry_date else (date.today() + timedelta(days=90))
                            f_exp = st.date_input("Expiry date", value=default_exp)
                            f_qty = st.number_input("Quantity", min_value=1, value=parsed.qty or 20, step=1)
                        with c2:
                            f_batch = st.text_input("Batch no.", value=parsed.batch_no or "BATCH-01")
                            f_ptr = st.number_input("Your cost each (₹)", min_value=1.0, value=float(parsed.purchase_rate or 80.0), step=1.0)
                        f_dist = st.selectbox("Supplier", [d["name"] for d in list_distributors()])
                        f_sched = st.selectbox("Type", ["General / OTC (no prescription)", "Prescription (Doctor Rx)"])

                        if st.form_submit_button("Confirm & Add Stock ✓", width="stretch"):
                            if not f_med.strip():
                                st.error("Please enter the medicine name.")
                            else:
                                add_stock_entry(
                                    medicine_name=f_med,
                                    batch_no=f_batch,
                                    expiry_date=f_exp.isoformat(),
                                    qty=int(f_qty),
                                    purchase_rate=float(f_ptr),
                                    distributor_name=f_dist,
                                    schedule_type="OTC" if f_sched.startswith("General") else "H",
                                )
                                st.toast(f"Added {f_qty} of {f_med}!")
                                st.session_state.page = "home"
                                st.rerun()
            else:
                with st.form("manual_add"):
                    m_name = st.text_input("Medicine name", placeholder="e.g. Pan-D Capsule")
                    c1, c2 = st.columns(2)
                    with c1:
                        m_exp = st.date_input("Expiry date", value=date.today() + timedelta(days=60))
                        m_qty = st.number_input("Quantity", min_value=1, value=30, step=1)
                    with c2:
                        m_batch = st.text_input("Batch no.", placeholder="e.g. PD9912")
                        m_ptr = st.number_input("Your cost each (₹)", min_value=1.0, value=95.0, step=1.0)
                    m_dist = st.selectbox("Supplier", [d["name"] for d in list_distributors()])
                    m_sched = st.selectbox("Type", ["General / OTC (no prescription)", "Prescription (Doctor Rx)"])

                    if st.form_submit_button("Save to Shop Stock ✓", width="stretch"):
                        if not m_name.strip() or not m_batch.strip():
                            st.error("Please enter medicine name and batch number.")
                        else:
                            add_stock_entry(
                                medicine_name=m_name,
                                batch_no=m_batch,
                                expiry_date=m_exp.isoformat(),
                                qty=int(m_qty),
                                purchase_rate=float(m_ptr),
                                distributor_name=m_dist,
                                schedule_type="OTC" if m_sched.startswith("General") else "H",
                            )
                            st.toast(f"Added {m_qty} of {m_name}!")
                            st.session_state.page = "home"
                            st.rerun()

    # =======================================================================
    # PAGE 4: PROOF & SMART REORDER TIPS
    # =======================================================================
    elif page == "tips":
        st.markdown('<div class="hero-h1">Buy Smarter & Proof</div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="hero-p">Prevent losses before buying, plus our 6-month simulation proving how early ExpiryRadar catches expiring stock.</div>',
            unsafe_allow_html=True,
        )
        with st.container(key="subpage_card"):
            # Seasonal Demand Alerts Section
            s_hdr, s_sel = st.columns([2.2, 1.1])
            with s_hdr:
                st.markdown("#### 🌤 Seasonal Demand Alerts")
                st.caption("Weather & seasonal shifts affecting your current shelf stock.")
            with s_sel:
                season_choices = {
                    f"Live ({date.today().strftime('%b')})": date.today().month,
                    "Summer Peak (Apr)": 4,
                    "Monsoon Peak (Jul)": 7,
                    "Post-Summer Drop (Oct)": 10,
                    "Winter Peak (Dec)": 12,
                }
                chosen_season_lbl = st.selectbox("Preview season", list(season_choices.keys()), label_visibility="collapsed")
            preview_alerts = get_seasonal_alerts(risks, month=season_choices[chosen_season_lbl])
            if preview_alerts:
                s_cols = st.columns(min(len(preview_alerts), 3), gap="medium")
                for scol, sa in zip(s_cols, preview_alerts[:3]):
                    with scol:
                        cls = "glass-red" if sa.direction == "drop" else "glass-green"
                        badge = f"📉 -{sa.change_pct}% Drop" if sa.direction == "drop" else f"📈 +{sa.change_pct}% Surge"
                        st.markdown(
                            f"""
                            <div class="glass-card {cls}" style="min-height:140px;">
                                <div>
                                    <span class="glass-tag">{badge} · {_inr(sa.stock_value_inr)} stock</span>
                                    <div class="glass-med" style="font-size:0.95rem;">{sa.headline}</div>
                                    <div class="glass-hint">{sa.advice}</div>
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
            st.divider()

            left_col, right_col = st.columns([1.0, 1.2], gap="large")
            with left_col:
                st.markdown("#### Stop over-buying")
                seen_meds: set[int] = set()
                shown_tips = 0
                for r in risks:
                    if r.reorder_hint and r.medicine_id not in seen_meds and shown_tips < 5:
                        seen_meds.add(r.medicine_id)
                        shown_tips += 1
                        st.markdown(f"**{r.medicine_name}**")
                        st.caption(r.reorder_hint)
                        st.divider()

            with right_col:
                st.markdown("#### 6-Month Backtest Proof")
                bt = run_backtest(seed=42, weeks=24)
                m1, m2, m3 = st.columns(3)
                m1.metric("Caught early", f"{bt.early_catch_recall_pct:.0f}%")
                m2.metric("False alarms", f"{bt.false_alarm_rate_pct:.0f}%")
                m3.metric("Cash saved", _inr(bt.net_saved_inr))

                bt_df = pd.DataFrame(bt.weekly_rows).set_index("week")[
                    ["baseline_cumulative_loss_inr", "advisor_cumulative_saved_inr"]
                ]
                bt_df.columns = ["Loss without app (₹)", "Saved with ExpiryRadar (₹)"]
                st.line_chart(bt_df, height=220)

                with st.expander("⚙️ Demo Settings & Compliance Note"):
                    st.text_input("Optional Gemini API Key (for camera OCR)", type="password", key="gemini_key")
                    if st.button("Reset Demo Data", width="stretch"):
                        reset_demo_db()
                        st.success("Demo data reset.")
                        st.rerun()
                    st.caption("Pre-loaded with sample pharmacy data. Follow local drug & biomedical waste rules for expired stock.")
