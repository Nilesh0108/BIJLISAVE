import csv
import os
from datetime import datetime, timedelta
import numpy as np
from werkzeug.security import generate_password_hash
from database.db import create_connection, init_db


DEFAULT_USERS = [
    ("Aarav Sharma (Admin)", "admin@bijlisave.in", "Admin@123", "admin"),
    ("Priya Nair (Officer)", "officer@bijlisave.in", "Officer@123", "officer"),
    ("Rajesh Verma (Inspector)", "inspector@bijlisave.in", "Inspector@123", "inspector"),
    ("Vikram Patel (Inspector)", "inspector2@bijlisave.in", "Inspector@123", "inspector"),
]

AREAS = [
    ("Indiranagar", "Bengaluru Urban", 12.9784, 77.6408),
    ("Koramangala", "Bengaluru Urban", 12.9352, 77.6245),
    ("Whitefield", "Bengaluru Urban", 12.9698, 77.7500),
    ("Jayanagar", "Bengaluru Urban", 12.9250, 77.5938),
    ("Yelahanka", "Bengaluru Rural", 13.1007, 77.5963),
]

FEEDERS = [
    ("FDR-IND-01", "Indiranagar", 2500.0),
    ("FDR-IND-02", "Indiranagar", 1800.0),
    ("FDR-KOR-01", "Koramangala", 3000.0),
    ("FDR-WHT-01", "Whitefield", 4500.0),
    ("FDR-JAY-01", "Jayanagar", 2200.0),
    ("FDR-YEL-01", "Yelahanka", 2000.0),
]

CONSUMER_TYPES = ["residential", "commercial", "industrial", "agricultural"]

BASE_LOAD_BY_TYPE = {
    "residential": (8.0, 22.0, 3.0),
    "commercial": (35.0, 95.0, 12.0),
    "industrial": (140.0, 320.0, 35.0),
    "agricultural": (18.0, 48.0, 7.0),
}


def generate_synthetic_csv(
    output_path: str,
    meter_codes=None,
    num_days: int = 90,
    seed: int = 42,
):
    """Generate a synthetic daily electricity consumption CSV with realistic anomalies."""
    rng = np.random.default_rng(seed)
    if meter_codes is None:
        meter_codes = [(f"MTR-{1001 + i}", CONSUMER_TYPES[i % 4]) for i in range(40)]

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    end_date = datetime(2026, 12, 1)
    start_date = end_date - timedelta(days=num_days - 1)

    # Pick specific meters to inject clear, reproducible real-world fraud/fault patterns
    anomalous_drop_idx = {2, 9, 17, 26}
    anomalous_bypass_idx = {4, 19, 33}
    anomalous_zero_idx = {5, 14, 31}
    anomalous_spike_idx = {7, 21, 35}
    anomalous_fluct_idx = {11, 28}

    rows = []
    for idx, (meter_code, c_type) in enumerate(meter_codes):
        low, high, sanctioned = BASE_LOAD_BY_TYPE.get(c_type, (10.0, 25.0, 5.0))
        base_units = rng.uniform(low, high)
        for day_offset in range(num_days):
            ts = start_date + timedelta(days=day_offset)
            weekend_factor = 0.85 if ts.weekday() >= 5 and c_type in ("commercial", "industrial") else 1.05
            seasonal = 1.0 + 0.08 * np.sin(2 * np.pi * day_offset / 30.0)
            noise = rng.normal(0.0, base_units * 0.08)
            units = max(0.5, (base_units * weekend_factor * seasonal) + noise)

            # Inject anomalies in the last 20 days
            if day_offset >= num_days - 20:
                if idx in anomalous_drop_idx and day_offset >= num_days - 12:
                    units = base_units * rng.uniform(0.12, 0.25)  # sudden consumption drop
                elif idx in anomalous_bypass_idx and day_offset >= num_days - 15:
                    units = base_units * rng.uniform(0.38, 0.48)  # sustained partial meter bypass
                elif idx in anomalous_zero_idx and (num_days - 10 <= day_offset <= num_days - 4):
                    units = 0.0  # suspicious zero-reading streak
                elif idx in anomalous_spike_idx and day_offset in (num_days - 5, num_days - 3):
                    units = base_units * rng.uniform(2.8, 3.8)  # sudden spike
                elif idx in anomalous_fluct_idx:
                    units = base_units * (2.4 if day_offset % 2 == 0 else 0.15)  # erratic meter

            voltage = round(float(rng.normal(230.0, 4.5)), 2)
            power_factor = round(float(np.clip(rng.normal(0.94, 0.03), 0.72, 0.99)), 3)
            current = round(float((units * 1000.0) / (24.0 * max(voltage, 1.0) * max(power_factor, 0.5))), 2)

            rows.append([
                meter_code,
                ts.strftime("%Y-%m-%d 00:00:00"),
                round(float(units), 3),
                voltage,
                current,
                power_factor,
            ])

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["meter_id", "timestamp", "units_consumed", "voltage", "current", "power_factor"])
        writer.writerows(rows)

    return output_path, len(rows)


def seed_database(config=None, force_readings: bool = False):
    """Populate initial users, areas, feeders, consumers, meters, and synthetic readings."""
    init_db(config)
    conn = create_connection(config)
    backend = (config or {}).get("DB_BACKEND", "sqlite").lower()
    ph = "%s" if backend == "mysql" else "?"

    try:
        cur = conn.cursor()

        # 1. Users
        for name, email, pw, role in DEFAULT_USERS:
            cur.execute(f"SELECT user_id FROM users WHERE email = {ph}", (email,))
            if not cur.fetchone():
                cur.execute(
                    f"INSERT INTO users (name, email, password_hash, role, status) VALUES ({ph}, {ph}, {ph}, {ph}, 'active')",
                    (name, email, generate_password_hash(pw), role),
                )

        # 2. Areas
        area_ids = {}
        for area_name, district, lat, lng in AREAS:
            cur.execute(f"SELECT area_id FROM areas WHERE area_name = {ph}", (area_name,))
            row = cur.fetchone()
            if row:
                area_ids[area_name] = row[0]
            else:
                cur.execute(
                    f"INSERT INTO areas (area_name, district, latitude, longitude) VALUES ({ph}, {ph}, {ph}, {ph})",
                    (area_name, district, lat, lng),
                )
                area_ids[area_name] = cur.lastrowid

        # 3. Feeders
        feeder_ids = []
        for feeder_code, area_name, capacity in FEEDERS:
            cur.execute(f"SELECT feeder_id FROM feeders WHERE feeder_code = {ph}", (feeder_code,))
            row = cur.fetchone()
            if row:
                feeder_ids.append((row[0], area_ids[area_name]))
            else:
                cur.execute(
                    f"INSERT INTO feeders (feeder_code, area_id, feeder_capacity) VALUES ({ph}, {ph}, {ph})",
                    (feeder_code, area_ids[area_name], capacity),
                )
                feeder_ids.append((cur.lastrowid, area_ids[area_name]))

        # 4. Consumers & Meters (40 consumers, 40 meters)
        rng = np.random.default_rng(42)
        meter_codes_with_types = []
        cur.execute("SELECT COUNT(*) FROM meters")
        existing_meters = cur.fetchone()[0]

        if existing_meters == 0:
            first_names = [
                "Ananya", "Rohan", "Karthik", "Meera", "Suresh", "Divya", "Arjun", "Lakshmi",
                "Nikhil", "Pooja", "Manoj", "Sneha", "Deepak", "Kavita", "Siddharth", "Neha",
                "Prakash", "Swati", "Ramesh", "Geeta",
            ]
            last_names = ["Rao", "Iyer", "Reddy", "Kulkarni", "Menon", "Gupta", "Joshi", "Verma"]
            for i in range(40):
                c_code = f"CON-{1001 + i}"
                c_type = CONSUMER_TYPES[i % len(CONSUMER_TYPES)]
                f_id, a_id = feeder_ids[i % len(feeder_ids)]
                area_base = AREAS[a_id - 1] if a_id - 1 < len(AREAS) else AREAS[0]
                lat = round(float(area_base[2] + rng.uniform(-0.018, 0.018)), 6)
                lng = round(float(area_base[3] + rng.uniform(-0.018, 0.018)), 6)

                if c_type == "residential":
                    c_name = f"{first_names[i % len(first_names)]} {last_names[i % len(last_names)]}"
                    load_kw = 3.0
                elif c_type == "commercial":
                    c_name = f"Sri {last_names[i % len(last_names)]} Enterprises #{i + 1}"
                    load_kw = 15.0
                elif c_type == "industrial":
                    c_name = f"Kaveri Precision Works #{i + 1}"
                    load_kw = 45.0
                else:
                    c_name = f"Nandi Agro Farm #{i + 1}"
                    load_kw = 10.0

                cur.execute(
                    f"INSERT INTO consumers (consumer_code, name, consumer_type, area_id, sanctioned_load_kw) VALUES ({ph}, {ph}, {ph}, {ph}, {ph})",
                    (c_code, c_name, c_type, a_id, load_kw),
                )
                c_id = cur.lastrowid

                m_code = f"MTR-{1001 + i}"
                m_type = "smart" if i % 4 != 3 else "conventional"
                m_status = "faulty" if i in (11, 28) else "active"
                install_date = (datetime(2023, 1, 15) + timedelta(days=i * 12)).strftime("%Y-%m-%d")

                cur.execute(
                    f"""INSERT INTO meters
                        (meter_code, consumer_id, feeder_id, meter_type, meter_status, installation_date, latitude, longitude)
                        VALUES ({ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph})""",
                    (m_code, c_id, f_id, m_type, m_status, install_date, lat, lng),
                )
                meter_codes_with_types.append((m_code, c_type))

        # 5. Seed readings if empty
        cur.execute("SELECT COUNT(*) FROM readings")
        existing_readings = cur.fetchone()[0]

        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        sample_csv_path = os.path.join(base_dir, "dataset", "raw", "sample_readings.csv")

        if existing_readings == 0 or force_readings:
            if not meter_codes_with_types:
                cur.execute(
                    "SELECT m.meter_code, c.consumer_type FROM meters m JOIN consumers c ON m.consumer_id = c.consumer_id ORDER BY m.meter_id"
                )
                meter_codes_with_types = [(r[0], r[1]) for r in cur.fetchall()]

            generate_synthetic_csv(sample_csv_path, meter_codes=meter_codes_with_types, num_days=90)

            cur.execute("SELECT meter_code, meter_id FROM meters")
            code_to_id = {r[0]: r[1] for r in cur.fetchall()}

            # Create initial upload batch record
            cur.execute(f"SELECT user_id FROM users WHERE role = 'admin' LIMIT 1")
            admin_row = cur.fetchone()
            admin_id = admin_row[0] if admin_row else 1

            with open(sample_csv_path, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                records = list(reader)

            cur.execute(
                f"""INSERT INTO upload_batches
                    (uploaded_by, filename, total_records, valid_records, invalid_records, processing_status, validation_report)
                    VALUES ({ph}, {ph}, {ph}, {ph}, 0, 'processed', 'Initial seeded synthetic dataset')""",
                (admin_id, "sample_readings.csv", len(records), len(records)),
            )
            batch_id = cur.lastrowid

            insert_rows = []
            for row in records:
                m_id = code_to_id.get(row["meter_id"])
                if m_id:
                    insert_rows.append((
                        m_id,
                        row["timestamp"],
                        float(row["units_consumed"]),
                        float(row["voltage"]),
                        float(row["current"]),
                        float(row["power_factor"]),
                        "valid",
                        batch_id,
                    ))

            ignore_kw = "INSERT IGNORE" if backend == "mysql" else "INSERT OR IGNORE"
            cur.executemany(
                f"""{ignore_kw} INTO readings
                    (meter_id, reading_timestamp, units_consumed, voltage, current, power_factor, reading_status, batch_id)
                    VALUES ({ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph})""",
                insert_rows,
            )

        conn.commit()
    finally:
        conn.close()
