"""Static data generator for GitHub Actions + GitHub Pages (KOSPI vs 연기금등)."""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_PATH = BASE_DIR / "public" / "data.json"
DEFAULT_START_DATE = "2025-01-01"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}
PENSION_GUBUN = "6000"  # 연기금등


def _fetch_json(url: str) -> dict | list:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_kospi_daily(start_date: str) -> dict[str, float]:
    """Fetch daily KOSPI close prices from Naver Stock API back to start_date (YYYY-MM-DD)."""
    prices: dict[str, float] = {}
    page = 1
    page_size = 60
    while True:
        url = f"https://m.stock.naver.com/api/index/KOSPI/price?pageSize={page_size}&page={page}"
        rows = _fetch_json(url)
        if not isinstance(rows, list) or not rows:
            break
        reached_start = False
        for row in rows:
            dt = row.get("localTradedAt", "")
            if not dt:
                continue
            if dt < start_date:
                reached_start = True
                continue
            close_str = str(row.get("closePrice", "")).replace(",", "")
            if close_str:
                prices[dt] = float(close_str)
        if reached_start or len(rows) < page_size:
            break
        page += 1
    return prices


def fetch_pension_daily(start_date: str) -> dict[str, float]:
    """Fetch daily KOSPI pension fund (연기금등, 6000) net buying in 억원 back to start_date."""
    start_compact = start_date.replace("-", "")
    daily: dict[str, float] = {}
    start_idx = 0
    page_size = 100
    while True:
        params = urllib.parse.urlencode(
            {
                "tradeType": "KRX",
                "marketType": "KOSPI",
                "startIdx": start_idx,
                "pageSize": page_size,
            }
        )
        url = f"https://stock.naver.com/api/domestic/market/trend/daily?{params}"
        payload = _fetch_json(url)
        content = payload.get("content", []) if isinstance(payload, dict) else []
        if not content:
            break
        reached_start = False
        for item in content:
            biz = str(item.get("bizdate", ""))
            if len(biz) != 8:
                continue
            if biz < start_compact:
                reached_start = True
                continue
            dt = f"{biz[:4]}-{biz[4:6]}-{biz[6:8]}"
            for entry in item.get("netAmounts", []):
                if str(entry.get("investorGubun")) == PENSION_GUBUN:
                    diff_krw = float(entry.get("diffValue", 0))
                    daily[dt] = round(diff_krw / 1e8, 2)
                    break
        # pyrefly: ignore[missing-attribute]
        if reached_start or payload.get("last", False) or len(content) < page_size:
            break
        start_idx += 1
    return daily


def build_dataset(start_date: str = DEFAULT_START_DATE) -> dict:
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_kospi = pool.submit(fetch_kospi_daily, start_date)
        f_pension = pool.submit(fetch_pension_daily, start_date)
        kospi_map = f_kospi.result()
        pension_map = f_pension.result()

    common_dates = sorted(set(kospi_map.keys()) & set(pension_map.keys()))
    cum = 0.0
    units = 0.0
    gross_buy = 0.0
    gross_abs = 0.0
    rows = []
    for dt in common_dates:
        kospi_val = kospi_map[dt]
        p_daily = pension_map[dt]
        cum = round(cum + p_daily, 2)
        units += p_daily / kospi_val
        if p_daily > 0:
            gross_buy += p_daily
        gross_abs += abs(p_daily)
        pnl = round(units * kospi_val - cum, 2)
        denom = gross_buy if gross_buy > 0 else gross_abs
        est_return = round((pnl / denom) * 100, 2) if denom > 0 else 0.0
        rows.append(
            {
                "date": dt,
                "kospi": kospi_val,
                "pension_daily": p_daily,
                "pension_cum": cum,
                "pension_pnl": pnl,
                "pension_est_return": est_return,
            }
        )

    return {
        "start_date": start_date,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        "count": len(rows),
        "data": rows,
    }


def main() -> None:
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    dataset = build_dataset(DEFAULT_START_DATE)
    OUTPUT_PATH.write_text(json.dumps(dataset, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {dataset['count']} rows to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
