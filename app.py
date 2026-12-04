"""ExpiryRadar — Accessible, Cached, Modular Bento UI for Pharmacies & Clinics."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from html import escape
from typing import Any
from urllib.parse import quote

import pandas as pd
import streamlit as st

from backtest import BacktestSummary, run_backtest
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
from risk_engine import BatchRisk, SeasonalAlert, get_seasonal_alerts, score_inventory
from ui_styles import (
    UI_TEXT,
    build_theme_css,
    render_action_glass_html,
    render_advice_card_html,
    render_metric_bento_html,
    render_seasonal_card_html,
)

st.set_page_config(
    page_title="ExpiryRadar — Smart Pharmacy Expiry Advisor",
    page_icon="🌿",
    layout="wide",
    initial_sidebar_state="collapsed",
)


@st.cache_data(show_spinner=False)
def _cached_backtest(seed: int, weeks: int) -> BacktestSummary:
    """Cache chronological backtest simulation to avoid re-running on UI interactions."""
    return run_backtest(seed=seed, weeks=weeks)


@st.cache_data(ttl=60, show_spinner=False)
def _load_inventory_bundle() -> tuple[list[BatchRisk], list[dict[str, Any]], list[SeasonalAlert], dict[str, Any], list[dict[str, Any]]]:
    """Load and score inventory once per cache window instead of every widget click."""
    batches, counts_by_med = fetch_active_inventory()
    partners = list_partner_shops()
    risks = score_inventory(batches, counts_by_med, partners=partners)
    seasonal_alerts = get_seasonal_alerts(risks)
    savings = get_savings_summary()
    distributors = list_distributors()
    return risks, partners, seasonal_alerts, savings, distributors


def _invalidate_cache() -> None:
    _load_inventory_bundle.clear()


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


def _build_partner_whatsapp_text(r: BatchRisk, partner: dict[str, Any]) -> str:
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


def _complete_action_and_refresh(
    r: BatchRisk,
    action_type: str | None = None,
    action_note: str | None = None,
    recovered_inr: float | None = None,
    new_status: str | None = None,
    toast_msg: str | None = None,
) -> None:
    """Persist action completion, clear cache, and refresh UI."""
    complete_batch_action(
        batch_id=r.batch_id,
        action_type=action_type or r.primary_action,
        action_note=action_note or r.action_detail,
        estimated_saved_inr=r.projected_loss_inr,
        actual_recovered_inr=r.estimated_recovery_inr if recovered_inr is None else recovered_inr,
        new_batch_status=new_status or r.new_status_on_done,
    )
    _invalidate_cache()
    if toast_msg:
        st.toast(toast_msg)
    st.rerun()


def _render_top_nav(txt: dict[str, str], total_meds: int) -> None:
    """Render skip link, brand mark, pill navigation, and quick accessibility controls."""
    st.markdown('<a class="skip-link" href="#main-content">Skip to main content</a>', unsafe_allow_html=True)
    nav_l, nav_c, nav_r = st.columns([1.2, 2.5, 1.3])
    with nav_l:
        st.markdown('<div class="brand-title">🌿 ExpiryRadar</div>', unsafe_allow_html=True)
    with nav_c:
        st.markdown('<nav aria-label="Primary navigation">', unsafe_allow_html=True)
        with st.container(key="nav_pills", horizontal=True, wrap=True):
            nav_items = [
                ("home", txt["nav_home"]),
                ("count", txt["nav_count"]),
                ("add", txt["nav_add"]),
                ("tips", txt["nav_tips"]),
            ]
            for pg, label in nav_items:
                pill_key = "pill_active" if st.session_state.page == pg else f"pill_idle_{pg}"
                with st.container(key=pill_key):
                    if st.button(label, key=f"nav_{pg}", width="stretch"):
                        st.session_state.page = pg
                        st.rerun()
        st.markdown("</nav>", unsafe_allow_html=True)
    with nav_r:
        a1, a2 = st.columns([1.3, 1.0])
        with a1:
            st.markdown(f'<div class="status-chip" role="status">🟢 {total_meds} Meds</div>', unsafe_allow_html=True)
        with a2:
            lang_lbl = "हिंदी" if st.session_state.lang == "en" else "EN"
            if st.button(lang_lbl, key="toggle_lang", help="Switch between English and Hindi", width="stretch"):
                st.session_state.lang = "hi" if st.session_state.lang == "en" else "en"
                st.rerun()


def _render_dashboard_page(
    txt: dict[str, str],
    risks: list[BatchRisk],
    partners: list[dict[str, Any]],
    seasonal_alerts: list[SeasonalAlert],
    savings: dict[str, Any],
) -> None:
    """Render the clean Bento Overview and Dark Action Plan dock."""
    expired_items = [r for r in risks if r.bucket == "EXPIRED"]
    red_items = [r for r in risks if r.bucket == "RED"]
    yellow_items = [r for r in risks if r.bucket == "YELLOW"]
    green_items = [r for r in risks if r.bucket == "GREEN"]
    urgent_items = expired_items + red_items

    at_risk_inr = sum(r.projected_loss_inr for r in urgent_items)
    watch_inr = sum(r.stock_cost_inr for r in yellow_items)

    st.markdown('<main id="main-content" tabindex="-1">', unsafe_allow_html=True)
    st.markdown(f'<h1 class="hero-h1">{_greeting()}, Pharmacy Owner</h1>', unsafe_allow_html=True)
    st.markdown(
        f'<p class="hero-p">We predict which medicines will expire unsold before it happens. '
        f'Today you have <strong>{len(urgent_items)} urgent items</strong> to act on and '
        f'<strong>{len(green_items)} batches</strong> moving safely.</p>',
        unsafe_allow_html=True,
    )

    b1, b2, b3 = st.columns([1.25, 1.0, 1.0], gap="medium")
    top_item = urgent_items[0] if urgent_items else None
    insight_html = (
        f"Handle <strong>{escape(top_item.medicine_name)}</strong> first — {escape(_plain_action(top_item))} "
        f"to protect <strong>{_inr(top_item.projected_loss_inr)}</strong>."
        if top_item
        else "All batches are moving at healthy speeds. Nothing is at risk right now."
    )
    season_headline = seasonal_alerts[0].headline if seasonal_alerts else None

    with b1:
        st.markdown(
            render_advice_card_html(txt["smart_advice"], insight_html, season_headline),
            unsafe_allow_html=True,
        )
    with b2:
        spark_svg = (
            '<svg width="74" height="26" viewBox="0 0 74 26" fill="none" aria-hidden="true">'
            '<path d="M2 20 C14 20, 18 8, 28 12 C38 16, 44 4, 54 9 C62 13, 66 5, 72 6" '
            'stroke="#E07A5F" stroke-width="2" stroke-linecap="round"/></svg>'
        )
        st.markdown(
            render_metric_bento_html(
                title=txt["cash_at_risk"],
                subtitle=f"{len(urgent_items)} urgent · {len(yellow_items)} watch ({_inr(watch_inr)})",
                value_text=_inr(at_risk_inr),
                unit_text="unsold est.",
                icon_char="⚠",
                svg_markup=spark_svg,
                aria_summary=f"{_inr(at_risk_inr)} across {len(urgent_items)} urgent items",
            ),
            unsafe_allow_html=True,
        )
    with b3:
        dots_svg = (
            '<svg width="74" height="26" viewBox="0 0 74 26" fill="none" aria-hidden="true">'
            '<circle cx="8" cy="18" r="2.5" fill="#4ADE80"/>'
            '<circle cx="20" cy="14" r="2.5" fill="#4ADE80"/>'
            '<circle cx="32" cy="16" r="2.5" fill="#4ADE80"/>'
            '<circle cx="44" cy="10" r="2.5" fill="#4ADE80"/>'
            '<circle cx="56" cy="8" r="2.5" fill="#4ADE80"/>'
            '<circle cx="68" cy="5" r="3" fill="#F9FAFB"/></svg>'
        )
        st.markdown(
            render_metric_bento_html(
                title=txt["loss_avoided"],
                subtitle="Recovered this month",
                value_text=_inr(savings["month_recovered_inr"]),
                unit_text="/ mo",
                icon_char="✓",
                svg_markup=dots_svg,
                aria_summary=f"{_inr(savings['month_recovered_inr'])} saved this month",
            ),
            unsafe_allow_html=True,
        )

    with st.container(key="dark_dock"):
        st.markdown(f'<h2 class="dock-header">{escape(txt["action_plan"])}</h2>', unsafe_allow_html=True)
        st.markdown(f'<p class="dock-sub">{escape(txt["action_sub"])}</p>', unsafe_allow_html=True)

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
                        render_action_glass_html(
                            card_cls=cls,
                            tag=tag,
                            medicine_name=r.medicine_name,
                            action_text=_plain_action(r),
                            loss_text=_inr(r.projected_loss_inr),
                            units_text=f"({r.projected_unsold} {r.unit}s)",
                            pct=pct,
                            fill_color=fill_col,
                        ),
                        unsafe_allow_html=True,
                    )
                    if st.button(
                        _done_label(r),
                        key=f"dock_done_{r.batch_id}",
                        help=f"Mark {r.medicine_name} action as complete",
                        width="stretch",
                    ):
                        _complete_action_and_refresh(
                            r,
                            toast_msg=f"Saved {_inr(r.estimated_recovery_inr)} on {r.medicine_name}!",
                        )

        _render_dock_drawers(urgent_items, yellow_items, risks, partners)
    st.markdown("</main>", unsafe_allow_html=True)


def _render_dock_drawers(
    urgent_items: list[BatchRisk],
    yellow_items: list[BatchRisk],
    risks: list[BatchRisk],
    partners: list[dict[str, Any]],
) -> None:
    """Render the 3 expandable drawers inside the dark dock."""
    d1, d2, d3 = st.columns(3, gap="medium")
    with d1:
        with st.expander(f"View all {len(urgent_items) + len(yellow_items)} flagged items"):
            for r in urgent_items + yellow_items:
                c_txt, c_btn = st.columns([2.3, 1.0])
                with c_txt:
                    dot = "⚫" if r.bucket == "EXPIRED" else ("🔴" if r.bucket == "RED" else "🟡")
                    st.markdown(f"**{dot} {r.medicine_name}** · {_inr(r.projected_loss_inr)} · {r.days_left}d")
                    st.caption(_plain_action(r))
                with c_btn:
                    if st.button("Done ✓", key=f"exp_done_{r.batch_id}", help=f"Complete {r.medicine_name}", width="stretch"):
                        _complete_action_and_refresh(r)

    with d2:
        return_items = [r for r in urgent_items if "Return" in r.primary_action]
        with st.expander(f"Distributor Return ({len(return_items)})"):
            if not return_items:
                st.caption("No distributor returns queued right now.")
            else:
                dists = sorted({r.distributor_name for r in return_items})
                chosen_dist = st.selectbox("Select supplier", dists, key="wa_sup")
                dist_rows = [r for r in return_items if r.distributor_name == chosen_dist]
                st.text_area("Copy & send on WhatsApp", value=_build_whatsapp_text(dist_rows, chosen_dist), height=150)

    with d3:
        transfer_candidates = [r for r in risks if r.bucket in ("RED", "YELLOW") and r.projected_unsold > 0]
        recommended_transfers = [r for r in transfer_candidates if "Transfer" in r.primary_action]
        with st.expander(f"🤝 Partner Shop Transfer ({len(recommended_transfers)})"):
            if not transfer_candidates or not partners:
                st.caption("No surplus medicines need partner transfer right now.")
            else:
                ordered_t = recommended_transfers + [r for r in transfer_candidates if r not in recommended_transfers]
                med_labels = {f"{r.medicine_name} ({r.projected_unsold} {r.unit}s · {r.days_left}d)": r for r in ordered_t}
                chosen_med_lbl = st.selectbox("Medicine to transfer", list(med_labels.keys()), key="tr_med")
                sel_med = med_labels[chosen_med_lbl]

                partner_labels = {f"{p['shop_name']} ({p['owner_name']})": p for p in partners}
                default_p_idx = next(
                    (idx_p for idx_p, p in enumerate(partners) if p["shop_name"] == sel_med.partner_shop_name),
                    0,
                )
                chosen_p_lbl = st.selectbox("Partner medical shop", list(partner_labels.keys()), index=default_p_idx, key="tr_shop")
                sel_partner = partner_labels[chosen_p_lbl]

                st.caption(f"📍 {sel_partner['area']} · 📞 {sel_partner['phone']}")
                wa_msg = _build_partner_whatsapp_text(sel_med, sel_partner)
                edited_msg = st.text_area(
                    "Auto-generated WhatsApp message",
                    value=wa_msg,
                    height=155,
                    key=f"tr_msg_{sel_med.batch_id}_{sel_partner['id']}",
                )
                wa_url = _wa_link(sel_partner["phone"], edited_msg)
                b_wa, b_tr = st.columns(2)
                with b_wa:
                    if wa_url:
                        st.link_button("Send WhatsApp ↗", wa_url, width="stretch")
                with b_tr:
                    if st.button("Mark Transferred ✓", key=f"tr_done_{sel_med.batch_id}", width="stretch"):
                        _complete_action_and_refresh(
                            sel_med,
                            action_type="Partner Shop Transfer",
                            action_note=f"Transferred to {sel_partner['shop_name']} ({sel_partner['owner_name']})",
                            recovered_inr=round(max(1, sel_med.projected_unsold) * sel_med.purchase_rate * 0.92, 2),
                            new_status="transferred",
                            toast_msg=f"Transferred {sel_med.medicine_name} to {sel_partner['shop_name']}!",
                        )

            st.divider()
            with st.popover("＋ Add nearby partner shop"):
                p_shop = st.text_input("Medical shop name", placeholder="e.g. Balaji Medicals", key="new_p_shop")
                p_owner = st.text_input("Owner name", placeholder="e.g. Mahesh Gupta", key="new_p_owner")
                p_phone = st.text_input("WhatsApp number", placeholder="+91 98...", key="new_p_phone")
                p_area = st.text_input("Area / Distance", placeholder="1.5 km · Main Market", key="new_p_area")
                if st.button("Save Partner Shop", key="save_partner_btn", width="stretch"):
                    if p_shop.strip() and p_owner.strip() and p_phone.strip():
                        add_partner_shop(shop_name=p_shop, owner_name=p_owner, phone=p_phone, area=p_area)
                        _invalidate_cache()
                        st.success(f"Added {p_shop}!")
                        st.rerun()
                    else:
                        st.error("Enter shop name, owner, and WhatsApp number.")


def _render_shelf_check_page(txt: dict[str, str], risks: list[BatchRisk]) -> None:
    """Render the 3-minute weekly shelf count screen."""
    st.markdown('<main id="main-content" tabindex="-1">', unsafe_allow_html=True)
    st.markdown(f'<h1 class="hero-h1">{escape(txt["shelf_title"])}</h1>', unsafe_allow_html=True)
    st.markdown(f'<p class="hero-p">{escape(txt["shelf_sub"])}</p>', unsafe_allow_html=True)

    with st.container(key="subpage_card"):
        search_q = st.text_input("Search medicine name", placeholder="Type a name (e.g. Azithral, Dolo)...")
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
                new_q = st.number_input(
                    f"Count for {med_name}",
                    min_value=0,
                    max_value=5000,
                    value=total_q,
                    step=1,
                    key=f"c_{med_id}",
                    label_visibility="collapsed",
                )
            with cr:
                if st.button("Save", key=f"sc_{med_id}", help=f"Save shelf count for {med_name}", width="stretch"):
                    record_medicine_count(med_id, int(new_q))
                    _invalidate_cache()
                    st.toast(f"Saved {med_name}: {new_q} {items[0].unit}s")
                    st.rerun()
            st.divider()

        if not search_q and len(ordered) > 10:
            st.caption(f"Showing top 10 priority items out of {len(ordered)}. Use search above for any medicine.")
    st.markdown("</main>", unsafe_allow_html=True)


def _render_add_stock_page(txt: dict[str, str], distributors: list[dict[str, Any]]) -> None:
    """Render Wholesale Bill Bulk Import, Strip Photo OCR, and Manual Entry."""
    st.markdown('<main id="main-content" tabindex="-1">', unsafe_allow_html=True)
    st.markdown(f'<h1 class="hero-h1">{escape(txt["add_title"])}</h1>', unsafe_allow_html=True)
    st.markdown(f'<p class="hero-p">{escape(txt["add_sub"])}</p>', unsafe_allow_html=True)

    dist_names = [d["name"] for d in distributors]

    with st.container(key="subpage_card"):
        mode = st.radio(
            "Choose stock entry method",
            ["🧾 Wholesale Bill (Bulk)", "📷 Scan Strip Photo", "✍️ Type Manually"],
            horizontal=True,
        )

        if mode.startswith("🧾"):
            st.caption("Upload or test 1 distributor bill to import 5–25 medicines at once (with invoice # saved for easy returns).")
            bill_preset = st.selectbox(
                "Try a sample wholesale purchase bill",
                [
                    "-- Pick a sample wholesale bill --",
                    "Mahavir Pharma — Monthly Restock (5 items)",
                    "Arogya Medisales — Seasonal Stock (4 items)",
                ],
            )
            bill_upload = st.file_uploader("Upload a purchase bill photo", type=["png", "jpg", "jpeg"], key="bill_up")
            pasted_bill = st.text_area(
                "Or paste bill lines (Name | Batch | EXP MM/YY | Qty | Rate | Type)",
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
                st.image(b_bytes, width=560, caption=f"Wholesale bill preview: {bill_preset if b_hint else 'Uploaded invoice'}")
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
                        dist_options = list(dist_names)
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
                    edited_df = st.data_editor(inv_df, width="stretch", hide_index=True, key="inv_editor")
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
                        _invalidate_cache()
                        st.toast(f"Imported {imported} medicines from {inv_no}!")
                        st.session_state.page = "home"
                        st.rerun()

        elif mode.startswith("📷"):
            sample_choice = st.selectbox(
                "Try a sample strip",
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
                st.image(img_bytes, width=420, caption=f"Scanned medicine strip: {sample_choice if hint_text else 'Uploaded strip'}")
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
                    f_dist = st.selectbox("Supplier", dist_names)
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
                            _invalidate_cache()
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
                m_dist = st.selectbox("Supplier", dist_names)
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
                        _invalidate_cache()
                        st.toast(f"Added {m_qty} of {m_name}!")
                        st.session_state.page = "home"
                        st.rerun()
    st.markdown("</main>", unsafe_allow_html=True)


def _render_tips_and_proof_page(txt: dict[str, str], risks: list[BatchRisk]) -> None:
    """Render Seasonal Alerts, Reorder Hints, Backtest Proof, and Accessibility Settings."""
    st.markdown('<main id="main-content" tabindex="-1">', unsafe_allow_html=True)
    st.markdown(f'<h1 class="hero-h1">{escape(txt["tips_title"])}</h1>', unsafe_allow_html=True)
    st.markdown(f'<p class="hero-p">{escape(txt["tips_sub"])}</p>', unsafe_allow_html=True)

    with st.container(key="subpage_card"):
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
            chosen_season_lbl = st.selectbox("Preview season", list(season_choices.keys()))

        preview_alerts = get_seasonal_alerts(risks, month=season_choices[chosen_season_lbl])
        if preview_alerts:
            s_cols = st.columns(min(len(preview_alerts), 3), gap="medium")
            for scol, sa in zip(s_cols, preview_alerts[:3]):
                with scol:
                    badge = (
                        f"📉 -{sa.change_pct}% Drop · {_inr(sa.stock_value_inr)} stock"
                        if sa.direction == "drop"
                        else f"📈 +{sa.change_pct}% Surge · {_inr(sa.stock_value_inr)} stock"
                    )
                    st.markdown(
                        render_seasonal_card_html(
                            is_drop=(sa.direction == "drop"),
                            badge=badge,
                            headline=sa.headline,
                            advice=sa.advice,
                        ),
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
            bt = _cached_backtest(seed=42, weeks=24)
            m1, m2, m3 = st.columns(3)
            m1.metric("Caught early", f"{bt.early_catch_recall_pct:.0f}%")
            m2.metric("False alarms", f"{bt.false_alarm_rate_pct:.0f}%")
            m3.metric("Cash saved", _inr(bt.net_saved_inr))

            bt_df = pd.DataFrame(bt.weekly_rows).set_index("week")[
                ["baseline_cumulative_loss_inr", "advisor_cumulative_saved_inr"]
            ]
            bt_df.columns = ["Loss without app (₹)", "Saved with ExpiryRadar (₹)"]
            st.line_chart(bt_df, height=220)

            with st.expander("⚙️ Accessibility, Demo Settings & Compliance"):
                large_mode = st.toggle(
                    "Large Text Mode (easier reading)",
                    value=st.session_state.large_text,
                    key="large_text_toggle",
                )
                if large_mode != st.session_state.large_text:
                    st.session_state.large_text = large_mode
                    st.rerun()

                st.text_input("Optional Gemini API Key (for camera OCR)", type="password", key="gemini_key")
                if st.button("Reset Demo Data", width="stretch"):
                    reset_demo_db()
                    _invalidate_cache()
                    st.success("Demo data reset.")
                    st.rerun()
                st.caption("Pre-loaded with sample pharmacy data. Follow local drug & biomedical waste rules for expired stock.")
    st.markdown("</main>", unsafe_allow_html=True)


def main() -> None:
    """Initialize state, load cached inventory, and route to the active screen."""
    init_db(seed_if_empty=True)

    if "page" not in st.session_state:
        st.session_state.page = "home"
    if "lang" not in st.session_state:
        st.session_state.lang = "en"
    if "large_text" not in st.session_state:
        st.session_state.large_text = False

    st.markdown(build_theme_css(large_text=st.session_state.large_text), unsafe_allow_html=True)
    txt = UI_TEXT.get(st.session_state.lang, UI_TEXT["en"])

    risks, partners, seasonal_alerts, savings, distributors = _load_inventory_bundle()
    total_meds = len({r.medicine_id for r in risks})

    with st.container(key="app_shell"):
        _render_top_nav(txt, total_meds)
        page = st.session_state.page
        if page == "home":
            _render_dashboard_page(txt, risks, partners, seasonal_alerts, savings)
        elif page == "count":
            _render_shelf_check_page(txt, risks)
        elif page == "add":
            _render_add_stock_page(txt, distributors)
        elif page == "tips":
            _render_tips_and_proof_page(txt, risks)


main()
