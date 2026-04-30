"""
database.py — loads 1mg_enriched_final.csv into SQLite with FTS5 on startup.

CSV Download Priority (tries each in order):
  1. CSV already exists on disk          → use it directly (fastest)
  2. CSV_URL env var set (Google Drive)  → download it securely
  3. Nothing found                        → raise clear error

Google Drive setup:
  - Upload 1mg_enriched_final.csv to Google Drive
  - Right-click → Share → "Anyone with the link" → Copy link
  - Your share link looks like:
      https://drive.google.com/file/d/1aBcDeFgHiJkLmNoPqRsTuVwXyZ/view
  - Copy the FILE_ID part:
      1aBcDeFgHiJkLmNoPqRsTuVwXyZ
  - In Railway dashboard → Variables → add:
      CSV_URL  = https://drive.google.com/uc?export=download&id=1aBcDeFgHiJkLmNoPqRsTuVwXyZ
      CSV_PATH = /app/1mg_enriched_final.csv
      DB_PATH  = /app/medicine.db

DO NOT put CSV_URL in your code or commit it to GitHub — only in Railway Variables.
"""

import os
import re
import sqlite3
import time
import urllib.request
import urllib.error
from pathlib import Path

import pandas as pd

DB_PATH  = os.getenv("DB_PATH",  "medicine.db")
CSV_PATH = os.getenv("CSV_PATH", "1mg_enriched_final.csv")
CSV_URL  = os.getenv("CSV_URL",  "")   # set in Railway Variables only


# ─────────────────────────────────────────────
# Google Drive download helpers
# ─────────────────────────────────────────────

def _gdrive_direct_url(url: str) -> str:
    """
    Converts any Google Drive share URL format to a direct download URL.

    Handles:
      https://drive.google.com/file/d/FILE_ID/view
      https://drive.google.com/open?id=FILE_ID
      https://drive.google.com/uc?export=download&id=FILE_ID  (already direct)
    """
    if "uc?export=download" in url:
        return url

    m = re.search(r"/file/d/([a-zA-Z0-9_-]+)", url)
    if m:
        return f"https://drive.google.com/uc?export=download&id={m.group(1)}"

    m = re.search(r"[?&]id=([a-zA-Z0-9_-]+)", url)
    if m:
        return f"https://drive.google.com/uc?export=download&id={m.group(1)}"

    return url


def _download_large_gdrive_file(file_url: str, dest_path: str):
    """
    Downloads a large file from Google Drive, handling the virus-scan
    confirmation page that Google shows for files > 100MB.

    Flow:
      Step 1 → GET direct URL → Google returns HTML warning page
      Step 2 → Extract confirm token from HTML
      Step 3 → GET URL + confirm token → actual file bytes stream
    """
    direct_url = _gdrive_direct_url(file_url)
    print(f"[DB] Downloading CSV from Google Drive ...")
    print(f"[DB] URL : {direct_url}")

    opener = urllib.request.build_opener()
    opener.addheaders = [
        ("User-Agent", "Mozilla/5.0"),
        ("Accept",     "text/html,application/xhtml+xml,*/*"),
    ]

    try:
        # ── Step 1: first request ──
        response     = opener.open(direct_url, timeout=30)
        content_type = response.headers.get("Content-Type", "")

        # Google returns HTML for large files (virus-scan warning)
        if "text/html" in content_type:
            html = response.read().decode("utf-8", errors="ignore")

            # Try to extract confirm token (Google uses different patterns)
            token_match = (
                re.search(r'confirm=([0-9A-Za-z_-]+)', html) or
                re.search(r'"confirm"\s*:\s*"([^"]+)"', html) or
                re.search(r'name="confirm"\s+value="([^"]+)"', html)
            )

            if token_match:
                token       = token_match.group(1)
                confirm_url = f"{direct_url}&confirm={token}"
                print(f"[DB] Large file — using confirm token ...")
                response    = opener.open(confirm_url, timeout=60)
            else:
                raise RuntimeError(
                    "Got HTML from Google Drive but couldn't find confirm token.\n"
                    "Make sure file sharing is set to 'Anyone with the link'."
                )

        # ── Step 2: stream file to disk in 1MB chunks ──
        total_bytes = 0
        chunk_size  = 1024 * 1024    # 1 MB
        last_log    = 0
        t0          = time.time()

        Path(dest_path).parent.mkdir(parents=True, exist_ok=True)

        with open(dest_path, "wb") as f:
            while True:
                chunk = response.read(chunk_size)
                if not chunk:
                    break
                f.write(chunk)
                total_bytes += len(chunk)
                mb      = total_bytes / (1024 * 1024)
                elapsed = time.time() - t0
                # Log progress every 20 MB
                if mb - last_log >= 20:
                    speed    = mb / elapsed if elapsed > 0 else 0
                    print(f"[DB]   {mb:.0f} MB  ({speed:.1f} MB/s) ...")
                    last_log = mb

        elapsed = time.time() - t0
        size_mb = total_bytes / (1024 * 1024)
        print(f"[DB] Download complete — {size_mb:.1f} MB in {elapsed:.0f}s")

    except urllib.error.HTTPError as e:
        raise RuntimeError(
            f"HTTP {e.code} error downloading CSV.\n"
            f"Check CSV_URL is correct and sharing is 'Anyone with the link'."
        ) from e
    except urllib.error.URLError as e:
        raise RuntimeError(
            f"Network error: {e.reason}\n"
            f"Check your CSV_URL environment variable in Railway."
        ) from e


def _ensure_csv():
    """
    Guarantees the CSV is on disk before we try to build the DB.
    Uses local file if present, otherwise downloads from Google Drive.
    """
    if os.path.exists(CSV_PATH):
        size_mb = os.path.getsize(CSV_PATH) / (1024 * 1024)
        print(f"[DB] CSV found locally ({size_mb:.0f} MB) — skipping download.")
        return

    if CSV_URL:
        _download_large_gdrive_file(CSV_URL, CSV_PATH)
        return

    raise FileNotFoundError(
        "\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        " CSV file not found. Fix one of these:\n\n"
        " LOCAL RUN:\n"
        "   Place '1mg_enriched_final.csv' in the same folder\n"
        "   as this script, then run again.\n\n"
        " RAILWAY DEPLOYMENT:\n"
        "   Go to Railway dashboard → your service → Variables\n"
        "   Add this variable:\n\n"
        "   CSV_URL = https://drive.google.com/uc?export=download&id=YOUR_FILE_ID\n\n"
        " HOW TO GET YOUR FILE_ID:\n"
        "   1. Upload 1mg_enriched_final.csv to Google Drive\n"
        "   2. Right-click the file → Share\n"
        "   3. Change to 'Anyone with the link' → Copy link\n"
        "      Link looks like:\n"
        "      https://drive.google.com/file/d/1aBcXYZ.../view\n"
        "   4. Your FILE_ID is the long string between /d/ and /view\n"
        "   5. Set CSV_URL = https://drive.google.com/uc?export=download&id=1aBcXYZ...\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
    )


# ─────────────────────────────────────────────
# Connection
# ─────────────────────────────────────────────

def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA cache_size=-64000")   # 64 MB page cache
    conn.execute("PRAGMA temp_store=MEMORY")
    return conn


# ─────────────────────────────────────────────
# Build DB
# ─────────────────────────────────────────────

def build_database():
    """
    Build the SQLite DB from CSV. Skips if DB already exists.
    Creates:
      - medicines      (main table, all 25 columns)
      - medicines_fts  (FTS5 virtual table for fast full-text search)
    """

    # Step 1 — ensure CSV is available (local or downloaded)
    _ensure_csv()

    # Step 2 — skip rebuild if DB already exists
    if os.path.exists(DB_PATH):
        print(f"[DB] Found existing '{DB_PATH}' — skipping rebuild.")
        return

    print(f"[DB] Building database from '{CSV_PATH}' ...")
    t0 = time.time()

    df = pd.read_csv(CSV_PATH, low_memory=False)

    # Normalise column names → snake_case for SQL
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]

    # Fill NaN so SQLite doesn't complain
    df = df.fillna("")

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")

    # Main table
    print(f"[DB] Writing {len(df):,} rows ...")
    df.to_sql("medicines", conn, if_exists="replace", index=True,
              index_label="id", chunksize=5000)

    # Indexes for fast filtered queries
    print("[DB] Creating indexes ...")
    for stmt in [
        "CREATE INDEX IF NOT EXISTS idx_category ON medicines(therapeutic_category)",
        "CREATE INDEX IF NOT EXISTS idx_form     ON medicines(dosage_form)",
        "CREATE INDEX IF NOT EXISTS idx_salt1    ON medicines(salt_1_name)",
        "CREATE INDEX IF NOT EXISTS idx_rx       ON medicines(prescription_required)",
        "CREATE INDEX IF NOT EXISTS idx_combo    ON medicines(is_combination)",
        "CREATE INDEX IF NOT EXISTS idx_quality  ON medicines(row_quality_score)",
    ]:
        conn.execute(stmt)

    # FTS5 full-text search index
    print("[DB] Building FTS5 index ...")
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
    db_size  = os.path.getsize(DB_PATH) / (1024 * 1024)
    print(f"[DB] Done in {elapsed:.1f}s — {len(df):,} rows | DB size: {db_size:.0f} MB")


# ─────────────────────────────────────────────
# Stats
# ─────────────────────────────────────────────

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