"""Static data generator for GitHub Actions + GitHub Pages (KOSPI vs 연기금등 / 외국인 / SOX)."""

from __future__ import annotations

import datetime
import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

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
FOREIGN_GUBUN = "9000"  # 외국인


def _fetch_json(url: str) -> dict | list:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_index_daily(build_url: Callable[[int, int], str], start_date: str) -> dict[str, float]:
    """Fetch daily index close prices from Naver Stock API back to start_date (YYYY-MM-DD)."""
    prices: dict[str, float] = {}
    page = 1
    page_size = 60
    while True:
        rows = _fetch_json(build_url(page, page_size))
        if not isinstance(rows, list) or not rows:
            break
        reached_start = False
        for row in rows:
            dt = str(row.get("localTradedAt", ""))[:10]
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


def fetch_trend_daily(start_date: str) -> dict[str, tuple[float, float]]:
    """Fetch daily KOSPI pension fund (6000) and foreign (9000) net buying in 억원."""
    start_compact = start_date.replace("-", "")
    daily: dict[str, tuple[float, float]] = {}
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
            pension = 0.0
            foreign = 0.0
            for entry in item.get("netAmounts", []):
                gubun = str(entry.get("investorGubun"))
                if gubun == PENSION_GUBUN:
                    pension = round(float(entry.get("diffValue", 0)) / 1e8, 2)
                elif gubun == FOREIGN_GUBUN:
                    foreign = round(float(entry.get("diffValue", 0)) / 1e8, 2)
            daily[dt] = (pension, foreign)
        if reached_start or payload.get("last", False) or len(content) < page_size:
            break
        start_idx += 1
    return daily


def build_dataset(start_date: str = DEFAULT_START_DATE) -> dict:
    sox_fetch_start = (
        datetime.date.fromisoformat(start_date) - datetime.timedelta(days=10)
    ).isoformat()

    with ThreadPoolExecutor(max_workers=3) as pool:
        f_kospi = pool.submit(
            fetch_index_daily,
            lambda p, s: f"https://m.stock.naver.com/api/index/KOSPI/price?pageSize={s}&page={p}",
            start_date,
        )
        f_trend = pool.submit(fetch_trend_daily, start_date)
        f_sox = pool.submit(
            fetch_index_daily,
            lambda p, s: f"https://api.stock.naver.com/index/.SOX/price?pageSize={s}&page={p}",
            sox_fetch_start,
        )
        kospi_map = f_kospi.result()
        trend_map = f_trend.result()
        sox_map = f_sox.result()

    common_dates = sorted(set(kospi_map.keys()) & set(trend_map.keys()))
    p_cum = 0.0
    p_units = 0.0
    p_gross_buy = 0.0
    p_gross_abs = 0.0
    f_cum = 0.0
    domestic = []

    for dt in common_dates:
        kospi_val = kospi_map[dt]
        p_daily, f_daily = trend_map[dt]

        p_cum = round(p_cum + p_daily, 2)
        p_units += p_daily / kospi_val
        if p_daily > 0:
            p_gross_buy += p_daily
        p_gross_abs += abs(p_daily)
        p_pnl = round(p_units * kospi_val - p_cum, 2)
        denom = p_gross_buy if p_gross_buy > 0 else p_gross_abs
        p_est_return = round((p_pnl / denom) * 100, 2) if denom > 0 else 0.0

        f_cum = round(f_cum + f_daily, 2)

        domestic.append(
            {
                "date": dt,
                "kospi": kospi_val,
                "pension_daily": p_daily,
                "pension_cum": p_cum,
                "pension_pnl": p_pnl,
                "pension_est_return": p_est_return,
                "foreign_daily": f_daily,
                "foreign_cum": f_cum,
            }
        )

    # Pair each KOSPI trading day with the most recent US SOX close strictly prior (US date < KR date)
    kospi_dates = sorted(kospi_map.keys())
    sox_dates = sorted(sox_map.keys())
    sox_rows = []
    s_idx = 0
    for kd in kospi_dates:
        while s_idx + 1 < len(sox_dates) and sox_dates[s_idx + 1] < kd:
            s_idx += 1
        if s_idx < len(sox_dates) and sox_dates[s_idx] < kd:
            ud = sox_dates[s_idx]
            sox_rows.append(
                {
                    "date": kd,
                    "sox_date": ud,
                    "kospi": kospi_map[kd],
                    "sox": sox_map[ud],
                }
            )

    return {
        "start_date": start_date,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        "count": len(domestic),
        "data": domestic,
        "sox_count": len(sox_rows),
        "sox_data": sox_rows,
    }


def main() -> None:
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    dataset = build_dataset(DEFAULT_START_DATE)
    OUTPUT_PATH.write_text(json.dumps(dataset, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {dataset['count']} domestic rows and {dataset['sox_count']} SOX rows to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
