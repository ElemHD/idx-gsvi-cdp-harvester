"""
Weekly-to-monthly Google Search Volume Index (GSVI) aggregation and log transformation.
"""

import datetime
from typing import List, Dict, Any, Optional
import numpy as np
import pandas as pd

def generate_target_months(start_year: int = 2021, end_year: int = 2024) -> List[str]:
    months = []
    for year in range(start_year, end_year + 1):
        for month in range(1, 13):
            months.append(f"{year}-{month:02d}")
    return months

TARGET_MONTHS_48 = generate_target_months(2021, 2024)

def parse_unix_timestamp_to_year_month(time_val: Any) -> Optional[str]:
    """
    Converts a 10-digit (seconds) or 13-digit (milliseconds) UNIX timestamp to 'YYYY-MM' in UTC.
    """
    try:
        ts = int(time_val)
        if ts > 100_000_000_000:
            ts = ts // 1000
        dt = datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc)
        return f"{dt.year:04d}-{dt.month:02d}"
    except Exception:
        return None

def aggregate_timeline_data(
    code: str,
    keyword_used: str,
    timeline_data: Optional[List[Dict[str, Any]]] = None,
    fetch_status: str = "OK"
) -> pd.DataFrame:
    """
    Aggregates weekly Google Trends timelineData into a balanced 48-month series (2021-01 to 2024-12)
    with arithmetic mean (GSVI_Raw), weekly peak (GSVI_Max_Week), and ln(1 + GSVI_Raw).
    """
    month_groups: Dict[str, List[float]] = {ym: [] for ym in TARGET_MONTHS_48}

    has_valid_data = False
    if timeline_data and isinstance(timeline_data, list) and len(timeline_data) > 0:
        for item in timeline_data:
            time_val = item.get("time")
            val_list = item.get("value", [])
            if not val_list:
                continue

            try:
                val = float(val_list[0])
            except (ValueError, TypeError, IndexError):
                val = 0.0

            ym = parse_unix_timestamp_to_year_month(time_val)
            if ym and ym in month_groups:
                month_groups[ym].append(val)
                has_valid_data = True

    overall_status = "OK" if has_valid_data else "ZERO_VOLUME"
    if fetch_status != "OK":
        overall_status = fetch_status

    records = []
    for ym in TARGET_MONTHS_48:
        vals = month_groups[ym]
        if vals:
            gsvi_raw = round(float(np.mean(vals)), 4)
            gsvi_max_week = int(np.max(vals))
            weeks_count = len(vals)
            status = overall_status
        else:
            gsvi_raw = 0.0
            gsvi_max_week = 0
            weeks_count = 0
            status = "ZERO_VOLUME" if overall_status == "ZERO_VOLUME" else "ZERO_VOLUME"

        ln_gsvi = round(float(np.log(1.0 + gsvi_raw)), 4)

        records.append({
            "Code": code,
            "Keyword_Used": keyword_used,
            "YearMonth": ym,
            "GSVI_Raw": gsvi_raw,
            "GSVI_Max_Week": gsvi_max_week,
            "Ln_GSVI": ln_gsvi,
            "Weeks_Count": weeks_count,
            "Fetch_Status": status,
        })

    return pd.DataFrame(records)

if __name__ == "__main__":
    df_zero = aggregate_timeline_data("TEST", "TEST", [], fetch_status="ZERO_VOLUME")
    print("Zero volume test rows:", len(df_zero))
    print(df_zero.head(3))
    print(df_zero.tail(3))
