import math
import re
from datetime import datetime, date
from typing import Optional


R_EARTH = 6371.0
WALK_SPEED_KMH = 5.0


def haversine(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlng / 2) ** 2
    return 2 * R_EARTH * math.asin(math.sqrt(a))


def time_to_seconds(t: str) -> int:
    if not t:
        return 0
    parts = t.split(":")
    try:
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
        elif len(parts) == 2:
            return int(parts[0]) * 3600 + int(parts[1]) * 60
    except ValueError:
        return 0
    return 0


def seconds_to_time(sec: int) -> str:
    sec = sec % 86400
    h = sec // 3600
    m = (sec % 3600) // 60
    s = sec % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def seconds_to_time_short(sec: int) -> str:
    sec = sec % 86400
    h = sec // 3600
    m = (sec % 3600) // 60
    return f"{h:02d}:{m:02d}"


def walk_duration_minutes(distance_km: float) -> float:
    return (distance_km / WALK_SPEED_KMH) * 60


def now_seconds() -> int:
    now = datetime.now()
    return now.hour * 3600 + now.minute * 60 + now.second


def today_date_str() -> str:
    return datetime.now().strftime("%Y%m%d")


def parse_date(dt_str: str) -> Optional[date]:
    if not dt_str:
        return None
    try:
        return datetime.strptime(dt_str, "%Y%m%d").date()
    except ValueError:
        pass
    try:
        return datetime.strptime(dt_str, "%Y-%m-%d").date()
    except ValueError:
        pass
    return None


def normalize_name(name: str) -> str:
    if not name:
        return ""
    n = name.lower().strip()
    n = re.sub(r"[^a-z0-9\s]", "", n)
    n = re.sub(r"\s+", " ", n)
    return n.strip()


def resolve_stop_name(name: str, stop_index) -> Optional[str]:
    norm = normalize_name(name)
    for sid, stop in stop_index._stops.items():
        if normalize_name(stop["stop_name"]) == norm:
            return sid
    for sid, stop in stop_index._stops.items():
        if norm in normalize_name(stop["stop_name"]) or normalize_name(stop["stop_name"]) in norm:
            return sid
    return None
