"""
database.py — loads 1mg_enriched_final.csv into SQLite with FTS5 on startup.
Run once: the .db file is reused on subsequent starts (fast).
"""

import sqlite3
import os
import time
import pandas as pd

DB_PATH  = os.getenv("DB_PATH",  "medicine.db")
CSV_PATH = os.getenv("CSV_PATH", "1mg_enriched_final.csv")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA cache_size=-64000")   # 64 MB page cache
    conn.execute("PRAGMA temp_store=MEMORY")
    return conn


def build_database():
    """
    Build the SQLite DB from CSV. Skips if DB already exists.
    Creates:
      - medicines        (main table, all 25 columns)
      - medicines_fts    (FTS5 virtual table for fast text search)
    """
    if os.path.exists(DB_PATH):
        print(f"[DB] Found existing {DB_PATH} — skipping rebuild.")
        return

    if not os.path.exists(CSV_PATH):
        raise FileNotFoundError(
            f"CSV not found at '{CSV_PATH}'. "
            f"Set CSV_PATH env var or place the file next to this script."
        )

    print(f"[DB] Building database from {CSV_PATH} ...")
    t0 = time.time()

    df = pd.read_csv(CSV_PATH, low_memory=False)

    # Normalise column names to snake_case for SQL
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]

    # Fill NaN so SQLite doesn't complain
    df = df.fillna("")

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")

    # Main table
    df.to_sql("medicines", conn, if_exists="replace", index=True,
              index_label="id", chunksize=5000)

    # Useful indexes
    conn.execute("CREATE INDEX IF NOT EXISTS idx_category ON medicines(therapeutic_category)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_form     ON medicines(dosage_form)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_salt1    ON medicines(salt_1_name)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_rx       ON medicines(prescription_required)")

    # FTS5 virtual table — covers product name + salt composition + salt_1_name
    conn.execute("DROP TABLE IF EXISTS medicines_fts")
    conn.execute("""
        CREATE VIRTUAL TABLE medicines_fts USING fts5(
            id UNINDEXED,
            product_name,
            salt_composition,
            salt_1_name,
            therapeutic_category,
            dosage_form,
            content='medicines',
            content_rowid='id',
            tokenize='unicode61 remove_diacritics 1'
        )
    """)
    conn.execute("""
        INSERT INTO medicines_fts(rowid, id, product_name, salt_composition,
                                  salt_1_name, therapeutic_category, dosage_form)
        SELECT id, id, product_name, salt_composition,
               salt_1_name, therapeutic_category, dosage_form
        FROM medicines
    """)
    conn.execute("INSERT INTO medicines_fts(medicines_fts) VALUES('optimize')")

    conn.commit()
    conn.close()

    elapsed = time.time() - t0
    print(f"[DB] Done in {elapsed:.1f}s — {len(df):,} rows indexed.")


def get_stats(conn: sqlite3.Connection) -> dict:
    row = conn.execute("""
        SELECT
            COUNT(*)                                        AS total,
            SUM(CASE WHEN image_status='valid' THEN 1 END) AS valid_images,
            SUM(CASE WHEN is_combination=1 THEN 1 END)     AS combinations,
            AVG(CAST(row_quality_score AS REAL))            AS avg_quality,
            COUNT(DISTINCT therapeutic_category)            AS categories,
            COUNT(DISTINCT dosage_form)                     AS dosage_forms
        FROM medicines
    """).fetchone()
    return dict(row)
