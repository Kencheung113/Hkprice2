"""SQLite storage for live Consumer Council price snapshots, user reports, and price change detection."""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parent / "price_watch.db"


def get_conn(db_path: Path = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path = DB_PATH) -> None:
    with get_conn(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                code TEXT PRIMARY KEY,
                brand TEXT NOT NULL,
                name TEXT NOT NULL,
                cat1 TEXT NOT NULL,
                cat2 TEXT DEFAULT '',
                cat3 TEXT DEFAULT '',
                prices_json TEXT NOT NULL,
                offers_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS price_changes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_code TEXT NOT NULL,
                product_name TEXT NOT NULL,
                supermarket_code TEXT NOT NULL,
                old_price REAL NOT NULL,
                new_price REAL NOT NULL,
                diff REAL NOT NULL,
                source TEXT NOT NULL DEFAULT 'official',
                changed_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sync_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )


def upsert_products_and_detect_changes(
    items: list[dict[str, Any]],
    source: str = "official",
    db_path: Path = DB_PATH,
) -> dict[str, Any]:
    """Save parsed products, compare against previous snapshot, and record real price changes."""
    now_iso = datetime.now(timezone.utc).isoformat()
    detected_changes: list[dict[str, Any]] = []

    with get_conn(db_path) as conn:
        existing_rows = conn.execute("SELECT code, prices_json FROM products").fetchall()
        existing_map = {r["code"]: json.loads(r["prices_json"]) for r in existing_rows}

        for item in items:
            code = item["code"]
            new_prices: dict[str, float] = item["prices"]
            old_prices = existing_map.get(code, {})

            for scode, new_p in new_prices.items():
                if scode in old_prices:
                    old_p = float(old_prices[scode])
                    diff = round(float(new_p) - old_p, 2)
                    if abs(diff) >= 0.01:
                        change = {
                            "product_code": code,
                            "product_name": f"{item['brand']} {item['name']}".strip(),
                            "supermarket_code": scode,
                            "old_price": old_p,
                            "new_price": float(new_p),
                            "diff": diff,
                            "source": source,
                            "changed_at": now_iso,
                        }
                        detected_changes.append(change)
                        conn.execute(
                            """
                            INSERT INTO price_changes
                            (product_code, product_name, supermarket_code, old_price, new_price, diff, source, changed_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                change["product_code"],
                                change["product_name"],
                                change["supermarket_code"],
                                change["old_price"],
                                change["new_price"],
                                change["diff"],
                                change["source"],
                                change["changed_at"],
                            ),
                        )

            # Merge prices if user reported for an existing product
            merged_prices = dict(old_prices) if source == "user_report" else {}
            merged_prices.update(new_prices)

            conn.execute(
                """
                INSERT INTO products (code, brand, name, cat1, cat2, cat3, prices_json, offers_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(code) DO UPDATE SET
                    brand=excluded.brand,
                    name=excluded.name,
                    cat1=excluded.cat1,
                    cat2=excluded.cat2,
                    cat3=excluded.cat3,
                    prices_json=excluded.prices_json,
                    offers_json=excluded.offers_json,
                    updated_at=excluded.updated_at
                """,
                (
                    code,
                    item["brand"],
                    item["name"],
                    item["cat1"],
                    item.get("cat2", ""),
                    item.get("cat3", ""),
                    json.dumps(merged_prices, ensure_ascii=False),
                    json.dumps(item.get("offers", {}), ensure_ascii=False),
                    now_iso,
                ),
            )

        conn.execute(
            "INSERT OR REPLACE INTO sync_meta (key, value) VALUES ('last_sync', ?)",
            (now_iso,),
        )
        conn.execute(
            "INSERT OR REPLACE INTO sync_meta (key, value) VALUES ('product_count', ?)",
            (str(len(items)),),
        )

    return {"synced": len(items), "changes": detected_changes, "synced_at": now_iso}
