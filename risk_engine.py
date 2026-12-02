"""FEFO Expiry-Risk Forecasting, Bucketing, Action Routing & Reorder Hints."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

# Lightweight seasonal multipliers by therapeutic category and calendar month (1..12)
SEASONAL_INDEX: dict[str, dict[int, float]] = {
    "Respiratory/Cold": {
        1: 1.30, 2: 1.20, 3: 0.95, 4: 0.75, 5: 0.70, 6: 0.85,
        7: 1.05, 8: 1.05, 9: 1.00, 10: 1.15, 11: 1.25, 12: 1.35,
    },
    "Hydration/Summer": {
        1: 0.70, 2: 0.80, 3: 1.10, 4: 1.35, 5: 1.40, 6: 1.25,
        7: 1.05, 8: 1.00, 9: 0.95, 10: 0.85, 11: 0.75, 12: 0.70,
    },
    "Allergy": {
        1: 0.90, 2: 1.10, 3: 1.25, 4: 1.15, 5: 0.95, 6: 0.90,
        7: 0.95, 8: 1.00, 9: 1.15, 10: 1.25, 11: 1.10, 12: 0.95,
    },
    "Monsoon/GI": {
        1: 0.80, 2: 0.80, 3: 0.85, 4: 0.95, 5: 1.00, 6: 1.20,
        7: 1.35, 8: 1.35, 9: 1.25, 10: 1.05, 11: 0.85, 12: 0.80,
    },
    "Year-Round": {m: 1.0 for m in range(1, 13)},
}


@dataclass(frozen=True)
class RateEstimate:
    daily_rate_base: float
    daily_rate_effective: float
    daily_rate_conservative: float
    seasonal_factor: float
    confidence: str  # High | Medium | Low
    intervals_used: int


@dataclass(frozen=True)
class BatchRisk:
    batch_id: int
    medicine_id: int
    medicine_name: str
    generic_name: str
    category: str
    schedule_type: str
    unit: str
    distributor_name: str
    distributor_phone: str
    invoice_no: str
    batch_no: str
    expiry_date: str
    days_left: int
    qty_remaining: int
    purchase_rate: float
    stock_cost_inr: float
    daily_rate_effective: float
    confidence: str
    effective_window_days: float
    expected_sales: float
    projected_unsold: int
    projected_loss_inr: float
    bucket: str  # EXPIRED | RED | YELLOW | GREEN
    primary_action: str
    action_detail: str
    new_status_on_done: str
    estimated_recovery_inr: float
    return_cutoff_days: int
    reorder_hint: str | None
    partner_shop_name: str = ""
    partner_owner_name: str = ""
    partner_phone: str = ""
    partner_area: str = ""


def match_partner_shop(category: str, partners: list[dict[str, Any]] | None) -> dict[str, Any]:
    """Pick the best nearby partner medical store whose demand matches this medicine category."""
    if not partners:
        return {
            "shop_name": "Nearby Partner Pharmacy",
            "owner_name": "Partner Owner",
            "phone": "",
            "area": "Nearby",
        }
    cat_lower = category.lower()
    for p in partners:
        cats = str(p.get("fast_moving_categories", "")).lower()
        if cat_lower in cats:
            return p
    return partners[0]


def estimate_sales_rate(
    count_history: list[dict[str, Any]],
    category: str = "Year-Round",
    ref_date: date | None = None,
    alpha: float = 0.35,
) -> RateEstimate:
    """Estimate daily sales rate using EWMA over stock count snapshots."""
    today = ref_date or date.today()
    seasonal = SEASONAL_INDEX.get(category, SEASONAL_INDEX["Year-Round"]).get(today.month, 1.0)

    if len(count_history) < 2:
        # Cold-start prior: minimal baseline until 2+ weekly counts are logged
        base = 0.25
        return RateEstimate(
            daily_rate_base=base,
            daily_rate_effective=round(base * seasonal, 4),
            daily_rate_conservative=round(base * seasonal * 0.65, 4),
            seasonal_factor=seasonal,
            confidence="Low",
            intervals_used=0,
        )

    observed_rates: list[float] = []
    for i in range(1, len(count_history)):
        prev = count_history[i - 1]
        curr = count_history[i]
        d_prev = date.fromisoformat(prev["counted_at"])
        d_curr = date.fromisoformat(curr["counted_at"])
        days_elapsed = max(1, (d_curr - d_prev).days)
        restocked = int(curr.get("restocked_qty", 0) or 0)
        sold = max(0, int(prev["qty_counted"]) + restocked - int(curr["qty_counted"]))
        observed_rates.append(sold / days_elapsed)

    ewma = observed_rates[0]
    for r in observed_rates[1:]:
        ewma = alpha * r + (1.0 - alpha) * ewma

    # Guard against literal zero when at least one sale happened historically, or keep small floor
    ewma_effective = ewma * seasonal
    n_intervals = len(observed_rates)
    if n_intervals >= 5:
        confidence = "High"
        cons_mult = 0.75
    elif n_intervals >= 2:
        confidence = "Medium"
        cons_mult = 0.70
    else:
        confidence = "Low"
        cons_mult = 0.65

    return RateEstimate(
        daily_rate_base=round(ewma, 4),
        daily_rate_effective=round(ewma_effective, 4),
        daily_rate_conservative=round(ewma_effective * cons_mult, 4),
        seasonal_factor=seasonal,
        confidence=confidence,
        intervals_used=n_intervals,
    )


def _route_action(
    *,
    bucket: str,
    days_left: int,
    qty_remaining: int,
    projected_unsold: int,
    purchase_rate: float,
    schedule_type: str,
    distributor_name: str,
    invoice_no: str,
    return_cutoff_days: int,
    accepts_expired_30d: bool,
    unit: str,
) -> tuple[str, str, str, float]:
    """Return (primary_action, action_detail, new_status_on_done, estimated_recovery_inr)."""
    at_risk_units = qty_remaining if bucket == "EXPIRED" else max(1, projected_unsold)
    at_risk_inr = round(at_risk_units * purchase_rate, 2)
    inv_tag = f" (Inv {invoice_no})" if invoice_no else ""
    is_otc = schedule_type.upper() == "OTC"

    if bucket == "EXPIRED":
        if days_left >= -30 and accepts_expired_30d:
            return (
                "Quarantine & Return (30d)",
                f"Move {qty_remaining} {unit}s to 'Expired – Not for Sale' bin & return to {distributor_name}{inv_tag} within 30 days of expiry.",
                "returned",
                round(qty_remaining * purchase_rate * 0.85, 2),
            )
        return (
            "Quarantine & Safe Disposal",
            f"Segregate {qty_remaining} {unit}s in 'Expired – Not for Sale' Yellow-category bin for authorized CBWTF disposal (BMW Rules 2016).",
            "disposed",
            0.0,
        )

    if bucket == "RED":
        if days_left <= return_cutoff_days:
            return (
                "Return for Credit Note",
                f"Return ~{at_risk_units} {unit}s to {distributor_name}{inv_tag} before {return_cutoff_days}d return cutoff closes (est. ₹{at_risk_inr:,.0f} credit).",
                "returned",
                round(at_risk_inr * 0.90, 2),
            )
        if is_otc:
            disc_pct = 20 if days_left <= 45 else 15
            recovered = round(at_risk_inr * (1.0 - disc_pct / 100.0), 2)
            return (
                f"OTC {disc_pct}% Discount / Bundle",
                f"Front-counter display & offer {disc_pct}% off or bundle on {at_risk_units} excess {unit}s ({days_left}d left).",
                "cleared",
                recovered,
            )
        return (
            "Partner Shop / Clinic Transfer",
            f"Schedule {schedule_type} Rx item: transfer ~{at_risk_units} {unit}s to a higher-volume partner pharmacy/clinic with invoice record.",
            "transferred",
            round(at_risk_inr * 0.92, 2),
        )

    if bucket == "YELLOW":
        days_to_cutoff = days_left - return_cutoff_days
        if 0 <= days_to_cutoff <= 21:
            return (
                "Watch Return Deadline",
                f"Return window for {distributor_name} closes in {days_to_cutoff}d. Keep batch front-loaded (FEFO) and prep return if unsold.",
                "returned",
                round(max(1, projected_unsold or round(qty_remaining * 0.3)) * purchase_rate * 0.90, 2),
            )
        return (
            "FEFO Front-Load & Monitor",
            f"Place this batch at front of shelf to dispense first; re-check count next week ({days_left}d to expiry).",
            "cleared",
            round(max(1, projected_unsold or round(qty_remaining * 0.2)) * purchase_rate, 2),
        )

    return ("No Action Needed", "Selling within safe shelf-life buffer.", "active", 0.0)


def compute_reorder_hint(
    *,
    medicine_name: str,
    unit: str,
    avg_monthly_purchased: float,
    daily_rate_effective: float,
    total_active_qty: int,
    purchase_rate: float,
) -> str | None:
    """Identify chronic over-ordering upstream and recommend a target order size."""
    est_monthly_sales = daily_rate_effective * 30.0
    if avg_monthly_purchased <= 0:
        return None
    if avg_monthly_purchased > max(10.0, est_monthly_sales * 1.35):
        excess_units = max(1, round(avg_monthly_purchased - est_monthly_sales))
        tied_cash = round(excess_units * purchase_rate)
        target_order = max(1, round(est_monthly_sales * 1.1))
        return (
            f"Buying ~{round(avg_monthly_purchased)} {unit}s/mo vs. selling ~{round(est_monthly_sales)}/mo. "
            f"Cut next order to ~{target_order} {unit}s (frees ~₹{tied_cash:,}/mo)."
        )
    if total_active_qty > est_monthly_sales * 2.5 and est_monthly_sales > 0:
        return f"Holding {total_active_qty} {unit}s (~{round(total_active_qty / max(daily_rate_effective, 0.05))}d stock). Pause reorders."
    return None


def score_inventory(
    batches: list[dict[str, Any]],
    counts_by_med: dict[int, list[dict[str, Any]]],
    ref_date: date | None = None,
    partners: list[dict[str, Any]] | None = None,
) -> list[BatchRisk]:
    """Run FEFO queue simulation across all active batches and return sorted BatchRisk items."""
    today = ref_date or date.today()

    # Group batches by medicine_id so FEFO queue cascades across batches of the same medicine
    by_med: dict[int, list[dict[str, Any]]] = {}
    for b in batches:
        by_med.setdefault(int(b["medicine_id"]), []).append(b)

    results: list[BatchRisk] = []
    for med_id, med_batches in by_med.items():
        med_batches_sorted = sorted(med_batches, key=lambda x: (x["expiry_date"], x["id"]))
        sample = med_batches_sorted[0]
        rate = estimate_sales_rate(
            counts_by_med.get(med_id, []),
            category=sample.get("category", "Year-Round"),
            ref_date=today,
        )
        total_active_qty = sum(int(b["qty_remaining"]) for b in med_batches_sorted)
        reorder_hint = compute_reorder_hint(
            medicine_name=sample["medicine_name"],
            unit=sample.get("unit", "strip"),
            avg_monthly_purchased=float(sample.get("avg_monthly_purchased", 0.0) or 0.0),
            daily_rate_effective=rate.daily_rate_effective,
            total_active_qty=total_active_qty,
            purchase_rate=float(sample["purchase_rate"]),
        )

        cumulative_clear_day = 0.0
        for b in med_batches_sorted:
            exp_date = date.fromisoformat(b["expiry_date"])
            days_left = (exp_date - today).days
            qty_rem = int(b["qty_remaining"])
            ptr = float(b["purchase_rate"])
            stock_cost = round(qty_rem * ptr, 2)
            return_cutoff = int(b.get("return_cutoff_days", 75) or 75)

            if days_left <= 0:
                bucket = "EXPIRED"
                eff_window = 0.0
                expected_sales = 0.0
                projected_unsold = qty_rem
            else:
                eff_window = max(0.0, days_left - cumulative_clear_day)
                expected_sales = rate.daily_rate_effective * eff_window
                expected_sales_cons = rate.daily_rate_conservative * eff_window
                projected_unsold = max(0, round(qty_rem - expected_sales))
                projected_unsold_cons = max(0, round(qty_rem - expected_sales_cons))

                # Advance FEFO queue for subsequent batches of the same medicine
                clear_days_needed = qty_rem / max(rate.daily_rate_effective, 0.05)
                cumulative_clear_day += min(eff_window, clear_days_needed) if eff_window > 0 else 0.0

                projected_loss_check = projected_unsold * ptr
                approaching_cutoff = (days_left <= return_cutoff + 15) and (qty_rem > expected_sales_cons)

                if (projected_unsold >= 1 and projected_loss_check >= 50.0) or (
                    days_left <= return_cutoff and projected_unsold >= 1
                ):
                    bucket = "RED"
                elif projected_unsold_cons >= 1 or approaching_cutoff or (eff_window > 0 and expected_sales < qty_rem * 1.25):
                    bucket = "YELLOW"
                else:
                    bucket = "GREEN"

            proj_loss = round(projected_unsold * ptr, 2)
            action, detail, done_status, est_recovery = _route_action(
                bucket=bucket,
                days_left=days_left,
                qty_remaining=qty_rem,
                projected_unsold=projected_unsold,
                purchase_rate=ptr,
                schedule_type=b.get("schedule_type", "OTC"),
                distributor_name=b.get("distributor_name", "Distributor"),
                invoice_no=b.get("invoice_no", ""),
                return_cutoff_days=return_cutoff,
                accepts_expired_30d=bool(b.get("accepts_expired_30d", 1)),
                unit=b.get("unit", "strip"),
            )
            matched_partner = match_partner_shop(b.get("category", "Year-Round"), partners)
            if "Transfer" in action and partners:
                detail = (
                    f"Transfer ~{max(1, projected_unsold)} {b.get('unit', 'strip')}s to "
                    f"{matched_partner['shop_name']} ({matched_partner.get('area', 'nearby')}) — sells fast there."
                )

            results.append(
                BatchRisk(
                    batch_id=int(b["id"]),
                    medicine_id=med_id,
                    medicine_name=b["medicine_name"],
                    generic_name=b.get("generic_name", ""),
                    category=b.get("category", "Year-Round"),
                    schedule_type=b.get("schedule_type", "OTC"),
                    unit=b.get("unit", "strip"),
                    distributor_name=b.get("distributor_name", "Distributor"),
                    distributor_phone=b.get("distributor_phone", ""),
                    invoice_no=b.get("invoice_no", ""),
                    batch_no=b["batch_no"],
                    expiry_date=b["expiry_date"],
                    days_left=days_left,
                    qty_remaining=qty_rem,
                    purchase_rate=ptr,
                    stock_cost_inr=stock_cost,
                    daily_rate_effective=rate.daily_rate_effective,
                    confidence=rate.confidence,
                    effective_window_days=round(eff_window, 1),
                    expected_sales=round(expected_sales, 1),
                    projected_unsold=projected_unsold,
                    projected_loss_inr=proj_loss,
                    bucket=bucket,
                    primary_action=action,
                    action_detail=detail,
                    new_status_on_done=done_status,
                    estimated_recovery_inr=est_recovery,
                    return_cutoff_days=return_cutoff,
                    reorder_hint=reorder_hint,
                    partner_shop_name=str(matched_partner.get("shop_name", "")),
                    partner_owner_name=str(matched_partner.get("owner_name", "")),
                    partner_phone=str(matched_partner.get("phone", "")),
                    partner_area=str(matched_partner.get("area", "")),
                )
            )

    priority = {"EXPIRED": 0, "RED": 1, "YELLOW": 2, "GREEN": 3}
    results.sort(key=lambda r: (priority[r.bucket], -r.projected_loss_inr, r.days_left))
    return results


@dataclass(frozen=True)
class SeasonalAlert:
    category: str
    direction: str  # "drop" | "surge"
    change_pct: int
    current_mult: float
    next_mult: float
    stock_value_inr: float
    medicine_names: list[str]
    headline: str
    advice: str


def get_seasonal_alerts(
    risks: list[BatchRisk],
    month: int | None = None,
) -> list[SeasonalAlert]:
    """Identify upcoming seasonal demand surges or off-season drops across active stock."""
    m_now = month or date.today().month
    m_next = (m_now % 12) + 1

    season_names = {
        12: "Winter", 1: "Winter", 2: "Late Winter",
        3: "Pre-Summer", 4: "Summer", 5: "Peak Summer", 6: "Early Monsoon",
        7: "Monsoon", 8: "Monsoon", 9: "Late Monsoon",
        10: "Post-Monsoon", 11: "Early Winter",
    }
    season_lbl = season_names.get(m_now, "This Month")

    by_cat: dict[str, list[BatchRisk]] = {}
    for r in risks:
        if r.bucket != "EXPIRED":
            by_cat.setdefault(r.category, []).append(r)

    alerts: list[SeasonalAlert] = []
    for cat, items in by_cat.items():
        if cat == "Year-Round" or cat not in SEASONAL_INDEX:
            continue
        curr_mult = SEASONAL_INDEX[cat][m_now]
        next_mult = SEASONAL_INDEX[cat][m_next]
        avg_mult = (curr_mult + next_mult) / 2.0
        pct_vs_normal = round((avg_mult - 1.0) * 100)

        meds = sorted({i.medicine_name for i in items})
        stock_val = round(sum(i.stock_cost_inr for i in items), 2)

        if avg_mult <= 0.85 or (next_mult - curr_mult <= -0.15):
            drop_pct = abs(min(pct_vs_normal, -15))
            alerts.append(
                SeasonalAlert(
                    category=cat,
                    direction="drop",
                    change_pct=drop_pct,
                    current_mult=curr_mult,
                    next_mult=next_mult,
                    stock_value_inr=stock_val,
                    medicine_names=meds,
                    headline=f"{season_lbl} Off-Season: {cat} (-{drop_pct}% demand)",
                    advice=(
                        f"Sales slow down by ~{drop_pct}% now. Pause bulk reorders and clear/return "
                        f"excess {', '.join(meds[:2])} before stock sits unsold."
                    ),
                )
            )
        elif avg_mult >= 1.15 or (next_mult - curr_mult >= 0.15):
            surge_pct = max(pct_vs_normal, 15)
            alerts.append(
                SeasonalAlert(
                    category=cat,
                    direction="surge",
                    change_pct=surge_pct,
                    current_mult=curr_mult,
                    next_mult=next_mult,
                    stock_value_inr=stock_val,
                    medicine_names=meds,
                    headline=f"{season_lbl} Surge: {cat} (+{surge_pct}% demand)",
                    advice=(
                        f"Demand is ~{surge_pct}% higher in {season_lbl.lower()}. Fast movers like "
                        f"{', '.join(meds[:2])} will clear quicker — avoid panic returns on borderline batches."
                    ),
                )
            )

    alerts.sort(key=lambda a: (0 if a.direction == "drop" else 1, -a.stock_value_inr))
    return alerts
