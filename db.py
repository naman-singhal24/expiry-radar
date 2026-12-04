"""SQLite persistence and synthetic Indian pharmacy seed data for ExpiryRadar."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterator

DEFAULT_DB_PATH = Path(os.environ.get("EXPIRY_RADAR_DB", Path(__file__).parent / "expiry_radar.db"))


@contextmanager
def get_conn(db_path: Path | str = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection with foreign keys and Row factory enabled."""
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: Path | str = DEFAULT_DB_PATH, seed_if_empty: bool = True) -> None:
    """Create database tables and optionally populate synthetic pharmacy demo data."""
    with get_conn(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS distributors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                phone TEXT NOT NULL DEFAULT '',
                return_cutoff_days INTEGER NOT NULL DEFAULT 75,
                accepts_expired_30d INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS medicines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                generic_name TEXT NOT NULL DEFAULT '',
                category TEXT NOT NULL DEFAULT 'Year-Round',
                schedule_type TEXT NOT NULL DEFAULT 'OTC',
                unit TEXT NOT NULL DEFAULT 'strip',
                avg_monthly_purchased REAL NOT NULL DEFAULT 0.0
            );

            CREATE TABLE IF NOT EXISTS batches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                medicine_id INTEGER NOT NULL REFERENCES medicines(id) ON DELETE CASCADE,
                distributor_id INTEGER REFERENCES distributors(id) ON DELETE SET NULL,
                invoice_no TEXT NOT NULL DEFAULT '',
                batch_no TEXT NOT NULL,
                expiry_date TEXT NOT NULL,
                qty_initial INTEGER NOT NULL,
                qty_remaining INTEGER NOT NULL,
                purchase_rate REAL NOT NULL,
                mrp REAL NOT NULL DEFAULT 0.0,
                received_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active'
            );

            CREATE TABLE IF NOT EXISTS stock_counts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                medicine_id INTEGER NOT NULL REFERENCES medicines(id) ON DELETE CASCADE,
                batch_id INTEGER REFERENCES batches(id) ON DELETE CASCADE,
                qty_counted INTEGER NOT NULL,
                restocked_qty INTEGER NOT NULL DEFAULT 0,
                counted_at TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'weekly_count'
            );

            CREATE TABLE IF NOT EXISTS action_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_id INTEGER NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
                action_type TEXT NOT NULL,
                action_note TEXT NOT NULL DEFAULT '',
                estimated_saved_inr REAL NOT NULL DEFAULT 0.0,
                actual_recovered_inr REAL NOT NULL DEFAULT 0.0,
                status TEXT NOT NULL DEFAULT 'done',
                acted_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS partner_shops (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                shop_name TEXT NOT NULL UNIQUE,
                owner_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                area TEXT NOT NULL DEFAULT '',
                fast_moving_categories TEXT NOT NULL DEFAULT 'Year-Round'
            );

            CREATE INDEX IF NOT EXISTS idx_batches_med_status ON batches (medicine_id, status, expiry_date);
            CREATE INDEX IF NOT EXISTS idx_counts_med_date ON stock_counts (medicine_id, counted_at);
            CREATE INDEX IF NOT EXISTS idx_actions_status_date ON action_logs (status, acted_at);
            """
        )

        count = conn.execute("SELECT COUNT(*) AS c FROM medicines").fetchone()["c"]
        if seed_if_empty and count == 0:
            _seed_demo_data(conn)
        else:
            p_count = conn.execute("SELECT COUNT(*) AS c FROM partner_shops").fetchone()["c"]
            if seed_if_empty and p_count == 0:
                _seed_partner_shops(conn)


def reset_demo_db(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    """Drop all data and re-seed fresh synthetic pharmacy demo data."""
    with get_conn(db_path) as conn:
        conn.executescript(
            """
            DELETE FROM action_logs;
            DELETE FROM stock_counts;
            DELETE FROM batches;
            DELETE FROM medicines;
            DELETE FROM distributors;
            DELETE FROM partner_shops;
            DELETE FROM sqlite_sequence;
            """
        )
        _seed_demo_data(conn)


def _seed_partner_shops(conn: sqlite3.Connection) -> None:
    """Seed nearby partner medical stores and clinics for fast-mover transfers."""
    partners = [
        ("Asha Medical & General Store", "Ramesh Verma", "+91 98204 33118", "1.2 km · Station Road", "Respiratory/Cold,Allergy"),
        ("Janata Clinic & Pharmacy", "Dr. Priya Nair", "+91 98119 64205", "0.8 km · Civil Lines", "Year-Round,Monsoon/GI"),
        ("Om Sai Medicos", "Suresh Patel", "+91 97650 88412", "2.1 km · Market Chowk", "Hydration/Summer,Year-Round"),
        ("Swasthya PHC Dispensary", "Anita Deshmukh", "+91 94221 19034", "3.4 km · Block Hospital Rd", "Allergy,Respiratory/Cold,Monsoon/GI"),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO partner_shops (shop_name, owner_name, phone, area, fast_moving_categories) VALUES (?, ?, ?, ?, ?)",
        partners,
    )


def _seed_demo_data(conn: sqlite3.Connection, today: date | None = None) -> None:
    """Populate 35 realistic Indian pharmacy medicines, distributors, batches, and 8 weeks of counts."""
    ref_day = today or date.today()
    _seed_partner_shops(conn)

    distributors = [
        ("Mahavir Pharma Distributors", "+91 98201 44210", 90, 1),
        ("Shree Ganesh Stockists", "+91 98112 77304", 75, 1),
        ("Arogya Medisales Pvt Ltd", "+91 97654 11890", 60, 1),
        ("District PHC Central Store", "+91 94220 55102", 45, 0),
    ]
    conn.executemany(
        "INSERT INTO distributors (name, phone, return_cutoff_days, accepts_expired_30d) VALUES (?, ?, ?, ?)",
        distributors,
    )
    dist_map = {
        row["name"]: row["id"]
        for row in conn.execute("SELECT id, name FROM distributors").fetchall()
    }

    # (name, generic, category, schedule_type, unit, avg_monthly_purchased, weekly_rates_8w, batches_spec)
    # batches_spec: list of (dist_name, invoice, batch_no, days_to_expiry, qty_init, qty_rem, ptr, mrp, status)
    catalog: list[tuple[Any, ...]] = [
        # --- RED & MULTI-BATCH FEFO EXAMPLES ---
        (
            "Azithral 500mg", "Azithromycin", "Respiratory/Cold", "H", "strip", 40,
            [3, 2, 3, 2, 2, 2, 2, 2],  # ~0.31/day
            [
                ("Mahavir Pharma Distributors", "INV-24091", "AZ9104", 35, 30, 14, 92.0, 119.0, "active"),
                ("Mahavir Pharma Distributors", "INV-24188", "AZ9412", 85, 30, 26, 92.0, 119.0, "active"),
            ],
        ),
        (
            "Montair LC", "Montelukast + Levocetirizine", "Allergy", "H", "strip", 35,
            [2, 1, 2, 1, 1, 2, 1, 1],  # ~0.2/day
            [
                ("Shree Ganesh Stockists", "SG-8812", "ML204A", 52, 25, 22, 165.0, 215.0, "active"),
            ],
        ),
        (
            "Electral ORS 21.8g", "Oral Rehydration Salts", "Hydration/Summer", "OTC", "sachet", 120,
            [8, 6, 5, 4, 5, 4, 3, 4],  # slowing down post-summer
            [
                ("Arogya Medisales Pvt Ltd", "AM-5120", "OR7721", 65, 80, 62, 16.5, 22.0, "active"),
            ],
        ),
        (
            "Augmentin 625 Duo", "Amoxicillin + Clavulanic Acid", "Year-Round", "H", "strip", 55,
            [6, 5, 6, 4, 5, 4, 5, 4],  # ~0.68/day
            [
                ("Mahavir Pharma Distributors", "INV-24075", "AG331B", 28, 30, 12, 178.0, 223.0, "active"),
                ("Mahavir Pharma Distributors", "INV-24201", "AG402C", 140, 40, 40, 178.0, 223.0, "active"),
            ],
        ),
        (
            "Benadryl Cough Syrup 100ml", "Diphenhydramine", "Respiratory/Cold", "OTC", "bottle", 45,
            [3, 4, 3, 2, 3, 2, 3, 2],  # ~0.38/day
            [
                ("Shree Ganesh Stockists", "SG-8790", "BN1109", 48, 36, 28, 98.0, 129.0, "active"),
            ],
        ),
        (
            "Shelcal 500", "Calcium + Vitamin D3", "Year-Round", "OTC", "strip", 50,
            [3, 2, 3, 3, 2, 2, 3, 2],  # ~0.35/day
            [
                ("Arogya Medisales Pvt Ltd", "AM-5092", "SC8810", 58, 35, 27, 108.0, 144.0, "active"),
            ],
        ),
        (
            "Telma 40", "Telmisartan", "Year-Round", "H", "strip", 60,
            [4, 3, 4, 3, 4, 3, 3, 3],
            [
                ("Mahavir Pharma Distributors", "INV-24110", "TM6120", 72, 40, 34, 172.0, 224.0, "active"),
            ],
        ),
        (
            "Pantocid DSR", "Pantoprazole + Domperidone", "Monsoon/GI", "H", "strip", 45,
            [1, 2, 1, 1, 2, 1, 1, 1],  # ~0.16/day -> ~15 sell in 95d vs 38 remaining
            [
                ("Arogya Medisales Pvt Ltd", "AM-5155", "PN7740", 95, 45, 38, 142.0, 190.0, "active"),
            ],
        ),
        # --- ALREADY EXPIRED (QUARANTINE / RETURN WITHIN 30D) ---
        (
            "Cetzine 10mg", "Cetirizine", "Allergy", "OTC", "strip", 30,
            [2, 1, 1, 1, 1, 0, 1, 0],
            [
                ("Shree Ganesh Stockists", "SG-7901", "CZ1004", -6, 20, 9, 15.0, 21.0, "active"),
                ("Shree Ganesh Stockists", "SG-8900", "CZ1512", 180, 25, 25, 15.0, 21.0, "active"),
            ],
        ),
        (
            "Oflox-OZ", "Ofloxacin + Ornidazole", "Monsoon/GI", "H", "strip", 25,
            [2, 1, 1, 1, 0, 1, 0, 1],
            [
                ("Arogya Medisales Pvt Ltd", "AM-4800", "OX331", -12, 15, 7, 112.0, 145.0, "active"),
            ],
        ),
        # --- YELLOW / BORDERLINE ITEMS ---
        (
            "Pan-D Capsule", "Pantoprazole + Domperidone", "Year-Round", "H", "strip", 70,
            [8, 9, 8, 7, 8, 7, 8, 7],
            [
                ("Mahavir Pharma Distributors", "INV-24130", "PD9901", 62, 70, 58, 148.0, 199.0, "active"),
            ],
        ),
        (
            "Volini Pain Gel 30g", "Diclofenac", "Year-Round", "OTC", "tube", 30,
            [3, 4, 3, 3, 3, 2, 3, 3],
            [
                ("Shree Ganesh Stockists", "SG-8840", "VL442", 82, 35, 30, 102.0, 135.0, "active"),
            ],
        ),
        (
            "Allegra 120mg", "Fexofenadine", "Allergy", "H", "strip", 28,
            [3, 2, 3, 2, 3, 2, 2, 3],
            [
                ("Arogya Medisales Pvt Ltd", "AM-5140", "AL709", 78, 30, 24, 184.0, 238.0, "active"),
            ],
        ),
        (
            "Becosules Capsules", "Vitamin B Complex", "Year-Round", "OTC", "strip", 65,
            [7, 8, 7, 8, 7, 6, 7, 7],
            [
                ("Mahavir Pharma Distributors", "INV-24144", "BC221", 84, 80, 74, 42.0, 55.0, "active"),
            ],
        ),
        (
            "Asthalin Inhaler", "Salbutamol", "Respiratory/Cold", "H", "inhaler", 18,
            [2, 2, 1, 2, 1, 2, 2, 1],
            [
                ("District PHC Central Store", "PHC-301", "AS108", 92, 24, 20, 122.0, 165.0, "active"),
            ],
        ),
        # --- GREEN / HEALTHY ITEMS ---
        (
            "Dolo 650", "Paracetamol", "Year-Round", "OTC", "strip", 140,
            [28, 32, 30, 35, 29, 31, 33, 30],
            [
                ("Mahavir Pharma Distributors", "INV-24210", "DL8821", 210, 150, 95, 24.0, 33.0, "active"),
            ],
        ),
        (
            "Crocin Advance 500", "Paracetamol", "Year-Round", "OTC", "strip", 90,
            [18, 20, 19, 21, 17, 19, 20, 18],
            [
                ("Shree Ganesh Stockists", "SG-8922", "CR5501", 240, 100, 62, 16.0, 22.0, "active"),
            ],
        ),
        (
            "Ecosprin 75", "Aspirin", "Year-Round", "H", "strip", 110,
            [24, 22, 25, 23, 24, 22, 25, 23],
            [
                ("Mahavir Pharma Distributors", "INV-24220", "EC1120", 300, 120, 75, 4.2, 5.8, "active"),
            ],
        ),
        (
            "Glycomet-GP 1", "Glimepiride + Metformin", "Year-Round", "H", "strip", 65,
            [14, 15, 13, 14, 15, 14, 13, 15],
            [
                ("Arogya Medisales Pvt Ltd", "AM-5201", "GL771", 190, 70, 48, 105.0, 138.0, "active"),
            ],
        ),
        (
            "Metrogyl 400", "Metronidazole", "Monsoon/GI", "H", "strip", 40,
            [8, 9, 7, 8, 9, 8, 7, 8],
            [
                ("District PHC Central Store", "PHC-315", "MT409", 180, 50, 26, 17.0, 23.0, "active"),
            ],
        ),
        (
            "Digene Gel Mint 200ml", "Antacid", "Year-Round", "OTC", "bottle", 32,
            [7, 6, 8, 7, 6, 7, 7, 6],
            [
                ("Shree Ganesh Stockists", "SG-8930", "DG302", 165, 40, 21, 118.0, 154.0, "active"),
            ],
        ),
        (
            "Otrivin Oxy Nasal Spray", "Oxymetazoline", "Respiratory/Cold", "OTC", "bottle", 28,
            [5, 6, 5, 5, 6, 5, 6, 5],
            [
                ("Mahavir Pharma Distributors", "INV-24235", "OT901", 150, 30, 18, 76.0, 99.0, "active"),
            ],
        ),
        (
            "Betadine Ointment 20g", "Povidone Iodine", "Year-Round", "OTC", "tube", 35,
            [7, 8, 7, 7, 8, 7, 6, 7],
            [
                ("Arogya Medisales Pvt Ltd", "AM-5215", "BT615", 220, 40, 24, 92.0, 120.0, "active"),
            ],
        ),
        (
            "Calpol 250 Suspension", "Paracetamol Pediatric", "Year-Round", "OTC", "bottle", 30,
            [6, 7, 6, 7, 6, 6, 7, 6],
            [
                ("District PHC Central Store", "PHC-322", "CP254", 175, 36, 20, 34.0, 45.0, "active"),
            ],
        ),
        (
            "Atorva 10mg", "Atorvastatin", "Year-Round", "H", "strip", 50,
            [11, 10, 11, 12, 10, 11, 11, 10],
            [
                ("Mahavir Pharma Distributors", "INV-24242", "AT882", 260, 60, 38, 62.0, 82.0, "active"),
            ],
        ),
        (
            "Combiflam", "Ibuprofen + Paracetamol", "Year-Round", "H", "strip", 80,
            [17, 18, 16, 18, 17, 19, 17, 18],
            [
                ("Shree Ganesh Stockists", "SG-8955", "CB319", 230, 90, 52, 34.0, 45.0, "active"),
            ],
        ),
        (
            "Limcee 500mg", "Vitamin C", "Year-Round", "OTC", "strip", 75,
            [15, 16, 15, 14, 16, 15, 16, 15],
            [
                ("Arogya Medisales Pvt Ltd", "AM-5230", "LM710", 250, 80, 46, 18.5, 25.0, "active"),
            ],
        ),
        (
            "Zincovit Tablets", "Multivitamin + Zinc", "Year-Round", "OTC", "strip", 60,
            [13, 12, 14, 12, 13, 12, 13, 12],
            [
                ("Mahavir Pharma Distributors", "INV-24250", "ZV501", 215, 65, 39, 82.0, 108.0, "active"),
            ],
        ),
        (
            "Norflox-TZ", "Norfloxacin + Tinidazole", "Monsoon/GI", "H", "strip", 30,
            [5, 6, 5, 4, 5, 5, 4, 5],
            [
                ("District PHC Central Store", "PHC-330", "NF902", 145, 36, 22, 68.0, 90.0, "active"),
            ],
        ),
        (
            "Vicks VapoRub 25ml", "Camphor + Menthol", "Respiratory/Cold", "OTC", "jar", 40,
            [8, 9, 8, 9, 8, 8, 9, 8],
            [
                ("Shree Ganesh Stockists", "SG-8968", "VV418", 270, 48, 28, 72.0, 95.0, "active"),
            ],
        ),
        (
            "Glucon-D Regular 200g", "Glucose", "Hydration/Summer", "OTC", "pack", 25,
            [2, 2, 1, 2, 1, 1, 1, 1],
            [
                ("Arogya Medisales Pvt Ltd", "AM-5110", "GD114", 60, 24, 18, 56.0, 74.0, "active"),
            ],
        ),
        (
            "Rantac 150", "Ranitidine/Famotidine", "Year-Round", "H", "strip", 50,
            [10, 11, 10, 10, 9, 11, 10, 10],
            [
                ("Mahavir Pharma Distributors", "INV-24260", "RN305", 195, 55, 32, 32.0, 42.0, "active"),
            ],
        ),
        (
            "Moov Spray 50g", "Diclofenac + Methyl Salicylate", "Year-Round", "OTC", "can", 22,
            [5, 4, 5, 4, 5, 4, 5, 4],
            [
                ("Shree Ganesh Stockists", "SG-8972", "MV662", 210, 28, 16, 152.0, 199.0, "active"),
            ],
        ),
    ]

    first_red_batch_ids: list[int] = []
    for name, generic, category, schedule, unit, avg_mo, weekly_sales, batch_specs in catalog:
        cur = conn.execute(
            """
            INSERT INTO medicines (name, generic_name, category, schedule_type, unit, avg_monthly_purchased)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (name, generic, category, schedule, unit, avg_mo),
        )
        med_id = cur.lastrowid

        # Insert 8 weekly historical count snapshots for this medicine
        # Work backwards from current total remaining stock so counts reconcile realistically
        total_current = sum(b[5] for b in batch_specs)
        running_qty = total_current
        snapshots: list[tuple[int, int, int, str]] = []
        snapshots.append((med_id, running_qty, 0, (ref_day - timedelta(days=1)).isoformat()))
        for idx, sold_that_week in enumerate(reversed(weekly_sales)):
            week_day = ref_day - timedelta(days=1 + (idx + 1) * 7)
            running_qty += sold_that_week
            snapshots.append((med_id, running_qty, 0, week_day.isoformat()))
        for m_id, qty_c, restocked, c_at in reversed(snapshots):
            conn.execute(
                """
                INSERT INTO stock_counts (medicine_id, batch_id, qty_counted, restocked_qty, counted_at, source)
                VALUES (?, NULL, ?, ?, ?, 'weekly_count')
                """,
                (m_id, qty_c, restocked, c_at),
            )

        for dist_name, inv, b_no, days_exp, q_init, q_rem, ptr, mrp, status in batch_specs:
            exp_date = (ref_day + timedelta(days=days_exp)).isoformat()
            rec_date = (ref_day - timedelta(days=60)).isoformat()
            b_cur = conn.execute(
                """
                INSERT INTO batches (
                    medicine_id, distributor_id, invoice_no, batch_no,
                    expiry_date, qty_initial, qty_remaining, purchase_rate, mrp, received_at, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (med_id, dist_map[dist_name], inv, b_no, exp_date, q_init, q_rem, ptr, mrp, rec_date, status),
            )
            if 30 < days_exp < 75:
                first_red_batch_ids.append(b_cur.lastrowid)

    # Seed 2 completed actions earlier this month so "Loss Avoided This Month" starts non-zero and transparent
    if len(first_red_batch_ids) >= 2:
        # Insert a completed historical returned batch to illustrate transparent savings tracking
        cur_m = conn.execute(
            """
            INSERT INTO medicines (name, generic_name, category, schedule_type, unit, avg_monthly_purchased)
            VALUES ('Sinarest New', 'Chlorpheniramine + Paracetamol', 'Respiratory/Cold', 'OTC', 'strip', 35)
            """
        )
        m_extra = cur_m.lastrowid
        cur_b = conn.execute(
            """
            INSERT INTO batches (
                medicine_id, distributor_id, invoice_no, batch_no,
                expiry_date, qty_initial, qty_remaining, purchase_rate, mrp, received_at, status
            ) VALUES (?, ?, 'INV-23990', 'SR881', ?, 30, 0, 64.0, 85.0, ?, 'returned')
            """,
            (
                m_extra,
                dist_map["Mahavir Pharma Distributors"],
                (ref_day + timedelta(days=50)).isoformat(),
                (ref_day - timedelta(days=90)).isoformat(),
            ),
        )
        month_start_day = ref_day.replace(day=1)
        acted_1 = max(month_start_day, ref_day - timedelta(days=2)).isoformat()
        acted_2 = max(month_start_day, ref_day - timedelta(days=5)).isoformat()
        conn.execute(
            """
            INSERT INTO action_logs (batch_id, action_type, action_note, estimated_saved_inr, actual_recovered_inr, status, acted_at)
            VALUES (?, 'Distributor Return', 'Returned 18 near-expiry strips under Credit Note CN-402', 1152.0, 1152.0, 'done', ?)
            """,
            (cur_b.lastrowid, acted_1),
        )

        cur_m2 = conn.execute(
            """
            INSERT INTO medicines (name, generic_name, category, schedule_type, unit, avg_monthly_purchased)
            VALUES ('Chericof Syrup 100ml', 'Dextromethorphan', 'Respiratory/Cold', 'OTC', 'bottle', 25)
            """
        )
        m_extra2 = cur_m2.lastrowid
        cur_b2 = conn.execute(
            """
            INSERT INTO batches (
                medicine_id, distributor_id, invoice_no, batch_no,
                expiry_date, qty_initial, qty_remaining, purchase_rate, mrp, received_at, status
            ) VALUES (?, ?, 'SG-8700', 'CH210', ?, 20, 0, 88.0, 116.0, ?, 'returned')
            """,
            (
                m_extra2,
                dist_map["Shree Ganesh Stockists"],
                (ref_day + timedelta(days=40)).isoformat(),
                (ref_day - timedelta(days=95)).isoformat(),
            ),
        )
        conn.execute(
            """
            INSERT INTO action_logs (batch_id, action_type, action_note, estimated_saved_inr, actual_recovered_inr, status, acted_at)
            VALUES (?, 'OTC Bundle / Discount', 'Moved 12 bottles at 15% counter discount before expiry', 1056.0, 898.0, 'done', ?)
            """,
            (cur_b2.lastrowid, acted_2),
        )


def list_distributors(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM distributors ORDER BY name").fetchall()
        return [dict(r) for r in rows]


def list_medicines(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM medicines ORDER BY name").fetchall()
        return [dict(r) for r in rows]


def list_partner_shops(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM partner_shops ORDER BY shop_name").fetchall()
        return [dict(r) for r in rows]


def add_partner_shop(
    *,
    shop_name: str,
    owner_name: str,
    phone: str,
    area: str = "",
    fast_moving_categories: str = "Year-Round",
    db_path: Path | str = DEFAULT_DB_PATH,
) -> int:
    """Register a nearby medical shop or clinic for surplus/near-expiry stock transfers."""
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            INSERT OR REPLACE INTO partner_shops (shop_name, owner_name, phone, area, fast_moving_categories)
            VALUES (?, ?, ?, ?, ?)
            """,
            (shop_name.strip(), owner_name.strip(), phone.strip(), area.strip(), fast_moving_categories.strip()),
        )
        return cur.lastrowid


def fetch_active_inventory(db_path: Path | str = DEFAULT_DB_PATH) -> tuple[list[dict[str, Any]], dict[int, list[dict[str, Any]]]]:
    """Return active batches joined with medicine/distributor info, and count history per medicine."""
    with get_conn(db_path) as conn:
        batches = [
            dict(r)
            for r in conn.execute(
                """
                SELECT
                    b.*,
                    m.name AS medicine_name,
                    m.generic_name,
                    m.category,
                    m.schedule_type,
                    m.unit,
                    m.avg_monthly_purchased,
                    COALESCE(d.name, 'Unknown Distributor') AS distributor_name,
                    COALESCE(d.phone, '') AS distributor_phone,
                    COALESCE(d.return_cutoff_days, 75) AS return_cutoff_days,
                    COALESCE(d.accepts_expired_30d, 1) AS accepts_expired_30d
                FROM batches b
                JOIN medicines m ON m.id = b.medicine_id
                LEFT JOIN distributors d ON d.id = b.distributor_id
                WHERE b.status = 'active' AND b.qty_remaining > 0
                ORDER BY m.name ASC, b.expiry_date ASC
                """
            ).fetchall()
        ]
        counts = conn.execute(
            """
            SELECT medicine_id, qty_counted, restocked_qty, counted_at, source
            FROM stock_counts
            ORDER BY counted_at ASC, id ASC
            """
        ).fetchall()

    counts_by_med: dict[int, list[dict[str, Any]]] = {}
    for row in counts:
        d = dict(row)
        counts_by_med.setdefault(d["medicine_id"], []).append(d)
    return batches, counts_by_med


def add_stock_entry(
    *,
    medicine_name: str,
    batch_no: str,
    expiry_date: str,
    qty: int,
    purchase_rate: float,
    mrp: float = 0.0,
    distributor_name: str = "Mahavir Pharma Distributors",
    invoice_no: str = "",
    category: str = "Year-Round",
    schedule_type: str = "OTC",
    unit: str = "strip",
    generic_name: str = "",
    db_path: Path | str = DEFAULT_DB_PATH,
    entry_date: date | None = None,
) -> int:
    """Create medicine/distributor if needed, insert a batch, and record restock count."""
    ref_day = (entry_date or date.today()).isoformat()
    with get_conn(db_path) as conn:
        dist = conn.execute("SELECT id FROM distributors WHERE name = ?", (distributor_name,)).fetchone()
        if dist is None:
            dist_cur = conn.execute(
                "INSERT INTO distributors (name) VALUES (?)",
                (distributor_name,),
            )
            dist_id = dist_cur.lastrowid
        else:
            dist_id = dist["id"]

        med = conn.execute("SELECT id, avg_monthly_purchased FROM medicines WHERE lower(name) = lower(?)", (medicine_name.strip(),)).fetchone()
        if med is None:
            med_cur = conn.execute(
                """
                INSERT INTO medicines (name, generic_name, category, schedule_type, unit, avg_monthly_purchased)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (medicine_name.strip(), generic_name.strip(), category, schedule_type, unit, float(qty)),
            )
            med_id = med_cur.lastrowid
        else:
            med_id = med["id"]

        b_cur = conn.execute(
            """
            INSERT INTO batches (
                medicine_id, distributor_id, invoice_no, batch_no,
                expiry_date, qty_initial, qty_remaining, purchase_rate, mrp, received_at, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active')
            """,
            (med_id, dist_id, invoice_no.strip(), batch_no.strip(), expiry_date, int(qty), int(qty), float(purchase_rate), float(mrp), ref_day),
        )
        batch_id = b_cur.lastrowid

        # Record total stock after restock so EWMA does not misinterpret restock as negative sales
        total_row = conn.execute(
            "SELECT COALESCE(SUM(qty_remaining), 0) AS total FROM batches WHERE medicine_id = ? AND status = 'active'",
            (med_id,),
        ).fetchone()
        conn.execute(
            """
            INSERT INTO stock_counts (medicine_id, batch_id, qty_counted, restocked_qty, counted_at, source)
            VALUES (?, ?, ?, ?, ?, 'restock')
            """,
            (med_id, batch_id, int(total_row["total"]), int(qty), ref_day),
        )
        return batch_id


def record_medicine_count(
    medicine_id: int,
    new_total_qty: int,
    db_path: Path | str = DEFAULT_DB_PATH,
    count_date: date | None = None,
    source: str = "weekly_count",
) -> None:
    """Update batch quantities using FEFO depletion and append a stock_counts snapshot."""
    ref_day = (count_date or date.today()).isoformat()
    new_total_qty = max(0, int(new_total_qty))
    with get_conn(db_path) as conn:
        active_batches = conn.execute(
            """
            SELECT id, qty_remaining
            FROM batches
            WHERE medicine_id = ? AND status = 'active' AND qty_remaining > 0
            ORDER BY expiry_date ASC, id ASC
            """,
            (medicine_id,),
        ).fetchall()
        current_total = sum(r["qty_remaining"] for r in active_batches)
        sold = max(0, current_total - new_total_qty)

        # Deplete earliest-expiring batches first (FEFO)
        remaining_to_deduct = sold
        for row in active_batches:
            if remaining_to_deduct <= 0:
                break
            deduct = min(row["qty_remaining"], remaining_to_deduct)
            new_q = row["qty_remaining"] - deduct
            conn.execute("UPDATE batches SET qty_remaining = ? WHERE id = ?", (new_q, row["id"]))
            remaining_to_deduct -= deduct

        # If counted higher than current total (correction), add to newest batch
        if new_total_qty > current_total and active_batches:
            newest = active_batches[-1]
            diff = new_total_qty - current_total
            conn.execute(
                "UPDATE batches SET qty_remaining = qty_remaining + ? WHERE id = ?",
                (diff, newest["id"]),
            )

        conn.execute(
            """
            INSERT INTO stock_counts (medicine_id, batch_id, qty_counted, restocked_qty, counted_at, source)
            VALUES (?, NULL, ?, 0, ?, ?)
            """,
            (medicine_id, new_total_qty, ref_day, source),
        )


def complete_batch_action(
    batch_id: int,
    action_type: str,
    action_note: str,
    estimated_saved_inr: float,
    actual_recovered_inr: float,
    new_batch_status: str = "returned",
    db_path: Path | str = DEFAULT_DB_PATH,
    acted_date: date | None = None,
) -> None:
    """Mark a recommended action complete, update batch status, and log savings."""
    ref_day = (acted_date or date.today()).isoformat()
    with get_conn(db_path) as conn:
        if new_batch_status in ("returned", "quarantined", "disposed", "transferred", "cleared"):
            conn.execute(
                "UPDATE batches SET status = ?, qty_remaining = CASE WHEN ? IN ('returned','transferred','cleared','disposed') THEN 0 ELSE qty_remaining END WHERE id = ?",
                (new_batch_status, new_batch_status, batch_id),
            )
        conn.execute(
            """
            INSERT INTO action_logs (batch_id, action_type, action_note, estimated_saved_inr, actual_recovered_inr, status, acted_at)
            VALUES (?, ?, ?, ?, ?, 'done', ?)
            """,
            (batch_id, action_type, action_note, float(estimated_saved_inr), float(actual_recovered_inr), ref_day),
        )


def get_savings_summary(db_path: Path | str = DEFAULT_DB_PATH, ref_date: date | None = None) -> dict[str, Any]:
    """Compute transparent monthly and all-time recovered rupees by action type."""
    today = ref_date or date.today()
    month_start = today.replace(day=1).isoformat()
    with get_conn(db_path) as conn:
        month_rows = conn.execute(
            """
            SELECT a.*, b.batch_no, m.name AS medicine_name
            FROM action_logs a
            JOIN batches b ON b.id = a.batch_id
            JOIN medicines m ON m.id = b.medicine_id
            WHERE a.status = 'done' AND a.acted_at >= ?
            ORDER BY a.acted_at DESC, a.id DESC
            """,
            (month_start,),
        ).fetchall()
        all_rows = conn.execute(
            "SELECT COALESCE(SUM(actual_recovered_inr), 0) AS total FROM action_logs WHERE status = 'done'"
        ).fetchone()

    logs = [dict(r) for r in month_rows]
    month_total = sum(r["actual_recovered_inr"] for r in logs)
    by_type: dict[str, float] = {}
    for r in logs:
        by_type[r["action_type"]] = by_type.get(r["action_type"], 0.0) + r["actual_recovered_inr"]

    return {
        "month_recovered_inr": round(month_total, 2),
        "all_time_recovered_inr": round(float(all_rows["total"]), 2),
        "by_type": by_type,
        "recent_logs": logs,
    }
