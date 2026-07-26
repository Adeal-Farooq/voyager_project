
from typing import Optional

from backend.core.spatial_grid import GridSpatialIndex, _haversine


class StopIndex:
    """Index of all GTFS stops, keyed by stop_id.

    Provides O(1) stop lookup by ID, O(1)* spatial search via grid index,
    and name-based fuzzy resolution for the user-facing search flow.
    * near-constant time for nearby queries (grid cell lookup + haversine filtering).
    """

    def __init__(self):
        self._stops = {}
        self._by_name = {}
        self._spatial = GridSpatialIndex(cell_size_deg=0.02)

    def build(self, stops_data: dict):
        self._stops = {}
        self._by_name = {}
        items_for_spatial = []
        for stop_id, stop in stops_data.items():
            entry = {
                "stop_id": stop_id,
                "stop_name": stop["stop_name"],
                "lat": stop["stop_lat"],
                "lng": stop["stop_lng"],
                "zone_id": stop["zone_id"],
                "stop_desc": stop["stop_desc"],
                "wheelchair_boarding": stop.get("wheelchair_boarding", 0),
                "parent_station": stop.get("parent_station", ""),
            }
            self._stops[stop_id] = entry
            items_for_spatial.append(entry)
            norm = self._normalize(stop["stop_name"])
            if norm not in self._by_name:
                self._by_name[norm] = []
            self._by_name[norm].append(entry)
        self._spatial.build(items_for_spatial, lat_key="lat", lng_key="lng")

    def lookup(self, stop_id: str) -> Optional[dict]:
        return self._stops.get(stop_id)

    def get_name(self, stop_id: str) -> str:
        s = self._stops.get(stop_id)
        return s["stop_name"] if s else stop_id

    def get_coords(self, stop_id: str) -> Optional[tuple]:
        s = self._stops.get(stop_id)
        if s:
            return (s["lat"], s["lng"])
        return None

    def resolve_name(self, name: str) -> Optional[str]:
        norm = self._normalize(name)
        if norm in self._by_name:
            return self._by_name[norm][0]["stop_id"]
        for candidate, entries in self._by_name.items():
            if norm in candidate or candidate in norm:
                return entries[0]["stop_id"]
        return None

    def find_nearby(self, lat: float, lng: float, radius_km: float, max_results: int = 50) -> list[dict]:
        return self._spatial.query(lat, lng, radius_km, max_results=max_results)

    def distance_between(self, stop_a: str, stop_b: str) -> float:
        a = self._stops.get(stop_a)
        b = self._stops.get(stop_b)
        if a and b:
            return _haversine(a["lat"], a["lng"], b["lat"], b["lng"])
        return float("inf")

    def statistics(self) -> dict:
        zones = set()
        wheelchair_count = 0
        parent_count = 0
        for s in self._stops.values():
            if s["zone_id"]:
                zones.add(s["zone_id"])
            if s["wheelchair_boarding"] == 1:
                wheelchair_count += 1
            if s["parent_station"]:
                parent_count += 1
        return {
            "total_stops": len(self._stops),
            "total_zones": len(zones),
            "wheelchair_accessible": wheelchair_count,
            "with_parent_station": parent_count,
            "unique_names": len(self._by_name),
        }

    def validation(self) -> list[str]:
        issues = []
        seen_coords = {}
        for stop_id, stop in self._stops.items():
            if stop["lat"] == 0 and stop["lng"] == 0:
                issues.append(f"Stop {stop_id} ({stop['stop_name']}) has zero coordinates")
            coord_key = (round(stop["lat"], 4), round(stop["lng"], 4))
            if coord_key in seen_coords:
                prev = seen_coords[coord_key]
                if prev != stop_id:
                    issues.append(f"Duplicate coordinates for stops {prev} and {stop_id}: {coord_key}")
            else:
                seen_coords[coord_key] = stop_id
        return issues

    def _normalize(self, name: str) -> str:
        import re
        n = name.lower().strip()
        n = re.sub(r"[^a-z0-9\s]", "", n)
        n = re.sub(r"\s+", " ", n)
        return n.strip()
