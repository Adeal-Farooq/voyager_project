from typing import Optional, List
from collections import defaultdict


class RouteIndex:
    """Index of all GTFS routes, keyed by route_id.

    Provides route metadata lookup, short-name (bus number) search,
    and access to all trips grouped by route.
    """

    def __init__(self):
        self._routes = {}
        self._by_short_name = defaultdict(list)

    def build(self, routes_data: dict):
        self._routes = {}
        self._by_short_name = defaultdict(list)
        for route_id, route in routes_data.items():
            entry = {
                "route_id": route_id,
                "route_short_name": route["route_short_name"],
                "route_long_name": route["route_long_name"],
                "route_type": route["route_type"],
                "agency_id": route["agency_id"],
                "route_desc": route.get("route_desc", ""),
                "route_color": route.get("route_color", ""),
                "route_text_color": route.get("route_text_color", ""),
            }
            self._routes[route_id] = entry
            sn = route["route_short_name"]
            if sn:
                self._by_short_name[sn].append(entry)

    def lookup(self, route_id: str) -> Optional[dict]:
        return self._routes.get(route_id)

    def get_short_name(self, route_id: str) -> str:
        r = self._routes.get(route_id)
        return r["route_short_name"] if r else route_id

    def find_by_short_name(self, short_name: str) -> list[dict]:
        return self._by_short_name.get(short_name, [])

    def find_routes_by_type(self, route_type: int) -> list[dict]:
        return [r for r in self._routes.values() if r["route_type"] == route_type]

    def get_all_route_ids(self) -> list:
        return list(self._routes.keys())

    def get_all_short_names(self) -> set:
        return set(self._by_short_name.keys())

    def statistics(self) -> dict:
        type_counts = defaultdict(int)
        for r in self._routes.values():
            type_counts[r["route_type"]] += 1
        return {
            "total_routes": len(self._routes),
            "unique_short_names": len(self._by_short_name),
            "route_type_breakdown": dict(type_counts),
        }

    def validation(self) -> list[str]:
        issues = []
        seen = set()
        for route_id, route in self._routes.items():
            if not route["route_short_name"] and not route["route_long_name"]:
                issues.append(f"Route {route_id} has no name")
            if route_id in seen:
                issues.append(f"Duplicate route_id: {route_id}")
            seen.add(route_id)
        return issues
