import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "businesses.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS businesses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    external_url TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT,
    subcategory TEXT,
    city TEXT,
    address TEXT,
    postcode TEXT,
    country TEXT,
    phone TEXT,
    email TEXT,
    website TEXT,
    latitude REAL,
    longitude REAL,
    rating REAL,
    review_count INTEGER,
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_businesses_city ON businesses(city);
CREATE INDEX IF NOT EXISTS idx_businesses_source ON businesses(source);
CREATE INDEX IF NOT EXISTS idx_businesses_category ON businesses(category);
"""

FIELDS = [
    "source", "external_url", "name", "category", "subcategory", "city",
    "address", "postcode", "country", "phone", "email", "website",
    "latitude", "longitude", "rating", "review_count",
]

EDITABLE_FIELDS = [
    "name", "category", "subcategory", "city", "address", "postcode",
    "country", "phone", "email", "website", "notes",
]


def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()


def upsert_business(record: dict):
    """Insert a scraped business, or refresh scraped fields if it already
    exists (keyed on external_url). Manual edits made via the webapp live in
    fields not touched here unless the scraper re-derives a new value."""
    conn = get_connection()
    cols = [c for c in FIELDS if c in record]
    placeholders = ", ".join(["?"] * len(cols))
    col_list = ", ".join(cols)
    update_clause = ", ".join(f"{c}=excluded.{c}" for c in cols if c != "external_url")
    sql = f"""
        INSERT INTO businesses ({col_list}, updated_at)
        VALUES ({placeholders}, datetime('now'))
        ON CONFLICT(external_url) DO UPDATE SET
            {update_clause},
            updated_at=datetime('now')
    """
    conn.execute(sql, [record.get(c) for c in cols])
    conn.commit()
    conn.close()


def update_business_field(business_id: int, field: str, value: str):
    if field not in EDITABLE_FIELDS:
        raise ValueError(f"Field '{field}' is not editable")
    conn = get_connection()
    conn.execute(
        f"UPDATE businesses SET {field} = ?, updated_at = datetime('now') WHERE id = ?",
        (value, business_id),
    )
    conn.commit()
    conn.close()


def delete_business(business_id: int):
    conn = get_connection()
    conn.execute("DELETE FROM businesses WHERE id = ?", (business_id,))
    conn.commit()
    conn.close()


def list_businesses(search: str = "", city: str = "", source: str = "", category: str = ""):
    conn = get_connection()
    clauses, params = [], []
    if search:
        clauses.append("(name LIKE ? OR email LIKE ? OR phone LIKE ? OR address LIKE ?)")
        term = f"%{search}%"
        params += [term, term, term, term]
    if city:
        clauses.append("city = ?")
        params.append(city)
    if source:
        clauses.append("source = ?")
        params.append(source)
    if category:
        clauses.append("category = ?")
        params.append(category)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"SELECT * FROM businesses {where} ORDER BY city, name", params
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def distinct_values(column: str):
    assert column in ("city", "source", "category")
    conn = get_connection()
    rows = conn.execute(
        f"SELECT DISTINCT {column} FROM businesses WHERE {column} IS NOT NULL AND {column} != '' ORDER BY {column}"
    ).fetchall()
    conn.close()
    return [r[0] for r in rows]


def counts():
    conn = get_connection()
    total = conn.execute("SELECT COUNT(*) FROM businesses").fetchone()[0]
    with_email = conn.execute("SELECT COUNT(*) FROM businesses WHERE email IS NOT NULL AND email != ''").fetchone()[0]
    with_phone = conn.execute("SELECT COUNT(*) FROM businesses WHERE phone IS NOT NULL AND phone != ''").fetchone()[0]
    conn.close()
    return {"total": total, "with_email": with_email, "with_phone": with_phone}
