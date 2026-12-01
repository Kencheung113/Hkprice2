"""Official Hong Kong Consumer Council Online Price Watch open data fetcher & parser."""
import csv
import io
from typing import Any
import httpx

OFFICIAL_JSON_URL = "https://online-price-watch.consumer.org.hk/opw/opendata/pricewatch.json"
OFFICIAL_CSV_ZH_URL = "https://online-price-watch.consumer.org.hk/opw/opendata/pricewatch_zh-Hant.csv"


def _pick_lang(val: Any) -> str:
    if isinstance(val, dict):
        return str(val.get("zh-Hant") or val.get("en") or val.get("zh-Hans") or "").strip()
    return str(val or "").strip()


def parse_pricewatch_json(raw_data: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Parse official Consumer Council pricewatch.json according to the DATA.GOV.HK data dictionary."""
    parsed: list[dict[str, Any]] = []
    for row in raw_data:
        code = str(row.get("code") or "").strip()
        if not code:
            continue
        prices: dict[str, float] = {}
        for p in row.get("prices") or []:
            scode = str(p.get("supermarketCode") or "").strip().upper()
            raw_price = p.get("price")
            try:
                val = float(raw_price)
                if scode and val > 0:
                    prices[scode] = round(val, 2)
            except (TypeError, ValueError):
                continue

        if not prices:
            continue

        offers: dict[str, str] = {}
        for o in row.get("offers") or []:
            scode = str(o.get("supermarketCode") or "").strip().upper()
            text = _pick_lang(o)
            if scode and text:
                offers[scode] = text

        parsed.append(
            {
                "code": code,
                "brand": _pick_lang(row.get("brand")),
                "name": _pick_lang(row.get("name")),
                "cat1": _pick_lang(row.get("cat1Name")) or "其他",
                "cat2": _pick_lang(row.get("cat2Name")),
                "cat3": _pick_lang(row.get("cat3Name")),
                "prices": prices,
                "offers": offers,
            }
        )
    return parsed


def parse_pricewatch_csv(csv_text: str) -> list[dict[str, Any]]:
    """Fallback parser for official Traditional Chinese CSV (pricewatch_zh-Hant.csv)."""
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
    grouped: dict[str, dict[str, Any]] = {}
    for row in reader:
        code = (row.get("貨品編號") or row.get("Product Code") or "").strip()
        if not code:
            continue
        scode = (row.get("超市代號") or row.get("Supermarket Code") or "").strip().upper()
        try:
            price = float(row.get("價格") or row.get("Price") or "")
        except ValueError:
            continue
        if not scode or price <= 0:
            continue

        if code not in grouped:
            grouped[code] = {
                "code": code,
                "brand": (row.get("品牌") or row.get("Brand") or "").strip(),
                "name": (row.get("貨品名稱") or row.get("Product Name") or "").strip(),
                "cat1": (row.get("貨品分類1") or row.get("Category 1") or "其他").strip(),
                "cat2": (row.get("貨品分類2") or row.get("Category 2") or "").strip(),
                "cat3": (row.get("貨品分類3") or row.get("Category 3") or "").strip(),
                "prices": {},
                "offers": {},
            }
        grouped[code]["prices"][scode] = round(price, 2)
        offer = (row.get("優惠") or row.get("Offers") or "").strip()
        if offer:
            grouped[code]["offers"][scode] = offer
    return list(grouped.values())


async def fetch_official_pricewatch(timeout: float = 30.0) -> list[dict[str, Any]]:
    """Fetch live data from Hong Kong Consumer Council Open Data (JSON first, CSV fallback)."""
    headers = {"User-Agent": "HK-Supermarket-Price-Watch/1.0 (+https://data.gov.hk)"}
    async with httpx.AsyncClient(timeout=timeout, headers=headers, follow_redirects=True) as client:
        try:
            resp = await client.get(OFFICIAL_JSON_URL)
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, list) and data:
                return parse_pricewatch_json(data)
        except Exception:
            pass

        resp_csv = await client.get(OFFICIAL_CSV_ZH_URL)
        resp_csv.raise_for_status()
        return parse_pricewatch_csv(resp_csv.text)
