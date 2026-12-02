"""24-week chronological backtest simulator to validate recall, false alarms, and ₹ savings."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from risk_engine import estimate_sales_rate, score_inventory


@dataclass(frozen=True)
class BacktestSummary:
    weeks_simulated: int
    medicines_count: int
    total_expired_baseline_inr: float
    caught_early_inr: float
    early_catch_recall_pct: float
    false_alarm_rate_pct: float
    net_saved_inr: float
    weekly_rows: list[dict[str, Any]]


def run_backtest(seed: int = 42, weeks: int = 24) -> BacktestSummary:
    """Replay 24 weeks of synthetic pharmacy operations without future leakage.

    Simulates:
    - 30 medicines (fast, medium, slow, and bulk-overordered seasonal batches)
    - Weekly stock counts logged every 7 days
    - Checking whether ExpiryRadar flags eventually-expired stock >= 35 days before expiry
    - Computing false alarm rate (flagged RED when the batch would actually clear naturally)
    """
    rng = random.Random(seed)
    start_day = date(2026, 1, 5)

    categories = ["Year-Round", "Respiratory/Cold", "Hydration/Summer", "Allergy", "Monsoon/GI"]
    sim_batches: list[dict[str, Any]] = []
    med_true_daily_rate: dict[int, float] = {}
    med_counts: dict[int, list[dict[str, Any]]] = {}

    for m_id in range(1, 31):
        cat = categories[m_id % len(categories)]
        is_slow_overbuy = m_id <= 10  # 10 problem items bought in excess bulk
        true_rate = rng.uniform(0.18, 0.45) if is_slow_overbuy else rng.uniform(1.1, 2.8)
        med_true_daily_rate[m_id] = true_rate

        qty_init = rng.randint(45, 90) if is_slow_overbuy else rng.randint(40, 100)
        exp_days = rng.randint(70, 145) if is_slow_overbuy else rng.randint(150, 240)
        ptr = round(rng.uniform(35.0, 185.0), 2)
        sched = "OTC" if m_id % 2 == 0 else "H"

        sim_batches.append(
            {
                "id": m_id,
                "medicine_id": m_id,
                "medicine_name": f"Med-{m_id:02d}",
                "generic_name": "",
                "category": cat,
                "schedule_type": sched,
                "unit": "strip",
                "avg_monthly_purchased": float(qty_init),
                "distributor_name": "Distributor A",
                "distributor_phone": "",
                "invoice_no": f"INV-{1000 + m_id}",
                "batch_no": f"B{m_id:03d}",
                "expiry_date": (start_day + timedelta(days=exp_days)).isoformat(),
                "qty_initial": qty_init,
                "qty_remaining": qty_init,
                "baseline_qty": qty_init,
                "purchase_rate": ptr,
                "return_cutoff_days": 75,
                "accepts_expired_30d": 1,
                "status": "active",
                "flagged_early_week": None,
                "ever_flagged_red": False,
                "recovered_inr": 0.0,
            }
        )
        med_counts[m_id] = [
            {"medicine_id": m_id, "qty_counted": qty_init, "restocked_qty": 0, "counted_at": start_day.isoformat()}
        ]

    weekly_rows: list[dict[str, Any]] = []
    cum_baseline_loss = 0.0
    cum_saved = 0.0

    for w in range(1, weeks + 1):
        curr_day = start_day + timedelta(days=w * 7)

        # Simulate 1 week of demand on baseline stock
        for b in sim_batches:
            if b["baseline_qty"] > 0 and date.fromisoformat(b["expiry_date"]) > curr_day:
                lam = med_true_daily_rate[b["medicine_id"]] * 7.0
                # Simple Poisson-like noise around weekly demand
                sold = max(0, round(rng.gauss(lam, max(0.5, lam ** 0.5))))
                b["baseline_qty"] = max(0, b["baseline_qty"] - sold)
            med_counts[b["medicine_id"]].append(
                {
                    "medicine_id": b["medicine_id"],
                    "qty_counted": b["baseline_qty"],
                    "restocked_qty": 0,
                    "counted_at": curr_day.isoformat(),
                }
            )
            b["qty_remaining"] = b["baseline_qty"]

        # Score active batches at week w using ONLY count history up to curr_day
        active_for_scoring = [
            b for b in sim_batches if b["baseline_qty"] > 0 and date.fromisoformat(b["expiry_date"]) >= curr_day
        ]
        risks = score_inventory(active_for_scoring, med_counts, ref_date=curr_day)
        risk_by_id = {r.batch_id: r for r in risks}

        week_expired_loss = 0.0
        week_saved = 0.0
        for b in sim_batches:
            exp_d = date.fromisoformat(b["expiry_date"])
            days_left = (exp_d - curr_day).days
            r = risk_by_id.get(b["id"])
            if r and r.bucket == "RED":
                b["ever_flagged_red"] = True
                if b["flagged_early_week"] is None and days_left >= 35:
                    b["flagged_early_week"] = w
                    # Assume 85% recovery if caught >=35 days early via return/transfer/OTC promo
                    if b["recovered_inr"] == 0.0:
                        est_save = round(r.projected_unsold * b["purchase_rate"] * 0.85, 2)
                        b["recovered_inr"] = est_save
                        week_saved += est_save

            # Check if batch expired this week (days_left in -6..0) in baseline
            if -6 <= days_left <= 0 and b["baseline_qty"] > 0:
                loss = round(b["baseline_qty"] * b["purchase_rate"], 2)
                week_expired_loss += loss

        cum_baseline_loss += week_expired_loss
        cum_saved += week_saved
        weekly_rows.append(
            {
                "week": w,
                "date": curr_day.isoformat(),
                "baseline_cumulative_loss_inr": round(cum_baseline_loss, 2),
                "advisor_cumulative_saved_inr": round(cum_saved, 2),
                "net_loss_with_advisor_inr": round(max(0.0, cum_baseline_loss - cum_saved), 2),
            }
        )

    # Compute final recall and false alarm metrics across all 30 batches
    end_day = start_day + timedelta(days=weeks * 7)
    expired_batches = [
        b for b in sim_batches if date.fromisoformat(b["expiry_date"]) <= end_day and b["baseline_qty"] > 0
    ]
    total_expired_inr = sum(b["baseline_qty"] * b["purchase_rate"] for b in expired_batches)
    caught_early_inr = sum(
        b["baseline_qty"] * b["purchase_rate"] for b in expired_batches if b["flagged_early_week"] is not None
    )

    red_flagged = [b for b in sim_batches if b["ever_flagged_red"]]
    false_alarms = [b for b in red_flagged if b["baseline_qty"] == 0]

    recall_pct = (caught_early_inr / total_expired_inr * 100.0) if total_expired_inr > 0 else 100.0
    false_alarm_pct = (len(false_alarms) / len(red_flagged) * 100.0) if red_flagged else 0.0

    return BacktestSummary(
        weeks_simulated=weeks,
        medicines_count=len(sim_batches),
        total_expired_baseline_inr=round(total_expired_inr, 2),
        caught_early_inr=round(caught_early_inr, 2),
        early_catch_recall_pct=round(recall_pct, 1),
        false_alarm_rate_pct=round(false_alarm_pct, 1),
        net_saved_inr=round(min(cum_saved, total_expired_inr), 2),
        weekly_rows=weekly_rows,
    )
