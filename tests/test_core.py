"""Core unit and integration tests for ExpiryRadar (compatible with both unittest and pytest)."""

from __future__ import annotations

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from backtest import run_backtest
from db import (
    add_partner_shop,
    add_stock_entry,
    complete_batch_action,
    fetch_active_inventory,
    get_savings_summary,
    init_db,
    list_partner_shops,
    record_medicine_count,
)
from ocr_parser import (
    make_sample_invoice_image,
    make_sample_strip_image,
    normalize_expiry_date,
    parse_invoice_text,
    parse_label_text,
)
from risk_engine import get_seasonal_alerts, match_partner_shop, score_inventory
from ui_styles import UI_TEXT, build_theme_css, render_action_glass_html, render_metric_bento_html


class TestExpiryRadarCore(unittest.TestCase):
    def test_fefo_multi_batch_cascading(self) -> None:
        today = date(2026, 6, 1)
        batches = [
            {
                "id": 1,
                "medicine_id": 10,
                "medicine_name": "Azithral 500",
                "generic_name": "Azithromycin",
                "category": "Year-Round",
                "schedule_type": "H",
                "unit": "strip",
                "avg_monthly_purchased": 30.0,
                "distributor_name": "Mahavir Pharma",
                "distributor_phone": "",
                "invoice_no": "INV-1",
                "batch_no": "B1",
                "expiry_date": (today + timedelta(days=40)).isoformat(),
                "qty_remaining": 20,
                "purchase_rate": 100.0,
                "return_cutoff_days": 75,
                "accepts_expired_30d": 1,
            },
            {
                "id": 2,
                "medicine_id": 10,
                "medicine_name": "Azithral 500",
                "generic_name": "Azithromycin",
                "category": "Year-Round",
                "schedule_type": "H",
                "unit": "strip",
                "avg_monthly_purchased": 30.0,
                "distributor_name": "Mahavir Pharma",
                "distributor_phone": "",
                "invoice_no": "INV-2",
                "batch_no": "B2",
                "expiry_date": (today + timedelta(days=80)).isoformat(),
                "qty_remaining": 30,
                "purchase_rate": 100.0,
                "return_cutoff_days": 75,
                "accepts_expired_30d": 1,
            },
        ]
        counts = {
            10: [
                {"qty_counted": 78, "restocked_qty": 0, "counted_at": (today - timedelta(days=56)).isoformat()},
                {"qty_counted": 71, "restocked_qty": 0, "counted_at": (today - timedelta(days=42)).isoformat()},
                {"qty_counted": 64, "restocked_qty": 0, "counted_at": (today - timedelta(days=28)).isoformat()},
                {"qty_counted": 57, "restocked_qty": 0, "counted_at": (today - timedelta(days=14)).isoformat()},
                {"qty_counted": 50, "restocked_qty": 0, "counted_at": today.isoformat()},
            ]
        }
        results = score_inventory(batches, counts, ref_date=today)
        by_batch = {r.batch_no: r for r in results}

        self.assertEqual(by_batch["B1"].projected_unsold, 0)
        self.assertEqual(by_batch["B2"].effective_window_days, 40.0)
        self.assertEqual(by_batch["B2"].projected_unsold, 10)
        self.assertEqual(by_batch["B2"].bucket, "RED")

    def test_otc_vs_schedule_h_action_routing(self) -> None:
        today = date(2026, 6, 1)
        counts = {
            1: [
                {"qty_counted": 52, "restocked_qty": 0, "counted_at": (today - timedelta(days=14)).isoformat()},
                {"qty_counted": 50, "restocked_qty": 0, "counted_at": today.isoformat()},
            ],
            2: [
                {"qty_counted": 52, "restocked_qty": 0, "counted_at": (today - timedelta(days=14)).isoformat()},
                {"qty_counted": 50, "restocked_qty": 0, "counted_at": today.isoformat()},
            ],
        }
        batches = [
            {
                "id": 1, "medicine_id": 1, "medicine_name": "Electral ORS", "generic_name": "",
                "category": "Year-Round", "schedule_type": "OTC", "unit": "pack",
                "avg_monthly_purchased": 40.0, "distributor_name": "Dist A", "distributor_phone": "",
                "invoice_no": "I1", "batch_no": "O1",
                "expiry_date": (today + timedelta(days=100)).isoformat(),
                "qty_remaining": 50, "purchase_rate": 20.0, "return_cutoff_days": 60, "accepts_expired_30d": 1,
            },
            {
                "id": 2, "medicine_id": 2, "medicine_name": "Montair LC", "generic_name": "",
                "category": "Year-Round", "schedule_type": "H", "unit": "strip",
                "avg_monthly_purchased": 40.0, "distributor_name": "Dist A", "distributor_phone": "",
                "invoice_no": "I2", "batch_no": "H1",
                "expiry_date": (today + timedelta(days=100)).isoformat(),
                "qty_remaining": 50, "purchase_rate": 100.0, "return_cutoff_days": 60, "accepts_expired_30d": 1,
            },
        ]
        res = {r.medicine_name: r for r in score_inventory(batches, counts, ref_date=today)}
        self.assertIn("Discount", res["Electral ORS"].primary_action)
        self.assertIn("Transfer", res["Montair LC"].primary_action)

    def test_ocr_date_normalization_variants(self) -> None:
        d1, c1, _ = normalize_expiry_date("EXP 03/27")
        self.assertEqual((d1, c1), ("2027-03-31", "High"))

        d2, c2, _ = normalize_expiry_date("USE BEFORE: MAR 2027")
        self.assertEqual((d2, c2), ("2027-03-31", "High"))

        d3, c3, _ = normalize_expiry_date("02-2028")
        self.assertEqual((d3, c3), ("2028-02-29", "Medium"))

        img_bytes, raw = make_sample_strip_image("Azithral 500mg (Near Expiry Foil)")
        self.assertGreater(len(img_bytes), 500)
        parsed = parse_label_text(raw)
        self.assertIn("AZITHRAL", parsed.medicine_name)
        self.assertEqual(parsed.batch_no, "AZ9821")
        self.assertIsNotNone(parsed.expiry_date)

    def test_db_roundtrip_and_fefo_count_depletion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_file = Path(td) / "test.db"
            init_db(db_file, seed_if_empty=True)
            batches, _ = fetch_active_inventory(db_file)
            self.assertGreaterEqual(len(batches), 30)

            b_id = add_stock_entry(
                medicine_name="TestMed 500",
                batch_no="TM999",
                expiry_date=(date.today() + timedelta(days=45)).isoformat(),
                qty=25,
                purchase_rate=50.0,
                db_path=db_file,
            )
            self.assertGreater(b_id, 0)

            batches2, _ = fetch_active_inventory(db_file)
            tm_batches = [b for b in batches2 if b["medicine_name"] == "TestMed 500"]
            self.assertEqual(len(tm_batches), 1)
            med_id = tm_batches[0]["medicine_id"]

            record_medicine_count(med_id, 20, db_path=db_file)
            batches3, _ = fetch_active_inventory(db_file)
            tm_after = [b for b in batches3 if b["id"] == b_id][0]
            self.assertEqual(tm_after["qty_remaining"], 20)

            complete_batch_action(
                batch_id=b_id,
                action_type="Distributor Return",
                action_note="Returned test batch",
                estimated_saved_inr=1000.0,
                actual_recovered_inr=900.0,
                new_batch_status="returned",
                db_path=db_file,
            )
            summary = get_savings_summary(db_file)
            self.assertGreaterEqual(summary["month_recovered_inr"], 900.0)

    def test_backtest_runs_cleanly(self) -> None:
        bt = run_backtest(seed=42, weeks=24)
        self.assertEqual(bt.weeks_simulated, 24)
        self.assertEqual(bt.medicines_count, 30)
        self.assertGreater(bt.total_expired_baseline_inr, 0)
        self.assertGreaterEqual(bt.early_catch_recall_pct, 50.0)
        self.assertEqual(len(bt.weekly_rows), 24)

    def test_partner_shop_transfer_matching_and_crud(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_file = Path(td) / "partners.db"
            init_db(db_file, seed_if_empty=True)
            partners = list_partner_shops(db_file)
            self.assertGreaterEqual(len(partners), 4)

            matched = match_partner_shop("Respiratory/Cold", partners)
            self.assertEqual(matched["shop_name"], "Asha Medical & General Store")

            add_partner_shop(
                shop_name="Balaji Medicals",
                owner_name="Mahesh Gupta",
                phone="+91 98200 11223",
                area="1.5 km · Main Market",
                fast_moving_categories="Year-Round",
                db_path=db_file,
            )
            partners2 = list_partner_shops(db_file)
            self.assertTrue(any(p["shop_name"] == "Balaji Medicals" for p in partners2))

            batches, counts = fetch_active_inventory(db_file)
            risks = score_inventory(batches, counts, partners=partners2)
            transfers = [r for r in risks if "Transfer" in r.primary_action]
            self.assertGreaterEqual(len(transfers), 1)
            self.assertTrue(transfers[0].partner_shop_name)
            self.assertTrue(transfers[0].partner_owner_name)
            self.assertTrue(transfers[0].partner_phone)

    def test_seasonal_alerts_surge_and_drop(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_file = Path(td) / "season.db"
            init_db(db_file, seed_if_empty=True)
            batches, counts = fetch_active_inventory(db_file)
            risks = score_inventory(batches, counts)

            dec_alerts = get_seasonal_alerts(risks, month=12)
            cats = {a.category: a for a in dec_alerts}
            self.assertEqual(cats["Hydration/Summer"].direction, "drop")
            self.assertEqual(cats["Respiratory/Cold"].direction, "surge")

            apr_alerts = get_seasonal_alerts(risks, month=4)
            apr_cats = {a.category: a for a in apr_alerts}
            self.assertEqual(apr_cats["Hydration/Summer"].direction, "surge")
            self.assertEqual(apr_cats["Respiratory/Cold"].direction, "drop")

    def test_wholesale_invoice_bulk_parsing(self) -> None:
        img_bytes, raw = make_sample_invoice_image("Mahavir Pharma — Monthly Restock (5 items)")
        self.assertGreater(len(img_bytes), 500)
        inv = parse_invoice_text(raw)
        self.assertEqual(inv.distributor_name, "Mahavir Pharma Distributors")
        self.assertEqual(inv.invoice_no, "INV-24910")
        self.assertEqual(len(inv.items), 5)
        self.assertEqual(inv.items[0].medicine_name, "Azithral 500mg")
        self.assertEqual(inv.items[0].batch_no, "AZ9921")
        self.assertEqual(inv.items[0].qty, 20)
        self.assertEqual(inv.items[0].schedule_type, "H")

    def test_accessibility_components_and_hindi_copy(self) -> None:
        self.assertEqual(set(UI_TEXT["en"].keys()), set(UI_TEXT["hi"].keys()))
        css = build_theme_css(large_text=True)
        self.assertIn(":focus-visible", css)
        self.assertIn(".skip-link", css)

        card = render_action_glass_html(
            card_cls="glass-red",
            tag="35 days left",
            medicine_name="Azithral <500>",
            action_text="Return to Mahavir",
            loss_text="₹460",
            units_text="(5 strips)",
            pct=40,
            fill_color="#E07A5F",
        )
        self.assertIn('role="progressbar"', card)
        self.assertIn('aria-valuenow="40"', card)
        self.assertIn("Azithral &lt;500&gt;", card)

        bento = render_metric_bento_html(
            title="Cash at Risk",
            subtitle="10 urgent",
            value_text="₹6,408",
            unit_text="unsold",
            icon_char="⚠",
            svg_markup='<svg aria-hidden="true"></svg>',
            aria_summary="₹6,408 at risk",
        )
        self.assertIn('role="status"', bento)
        self.assertIn('aria-label="Cash at Risk: ₹6,408 at risk"', bento)


if __name__ == "__main__":
    unittest.main()
