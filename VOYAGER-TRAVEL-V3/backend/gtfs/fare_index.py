from typing import Optional
from collections import defaultdict


class FareIndex:
    """Index of fare information from fare_attributes.txt and fare_rules.txt.

    Provides fare lookup by route, origin zone, and destination zone.
    Supports zone-based and route-specific pricing.
    """

    def __init__(self):
        self._attributes = {}
        self._rules = []
        self._by_route = defaultdict(list)
        self._by_origin = defaultdict(list)

    def build(self, fare_attributes_data: dict, fare_rules_data: list[dict]):
        self._attributes = {}
        self._rules = []
        self._by_route = defaultdict(list)
        self._by_origin = defaultdict(list)

        for fid, attr in fare_attributes_data.items():
            self._attributes[fid] = {
                "fare_id": fid,
                "price": attr["price"],
                "currency_type": attr["currency_type"],
                "payment_method": attr["payment_method"],
                "transfers": attr["transfers"],
                "transfer_duration": attr["transfer_duration"],
            }

        for rule in fare_rules_data:
            entry = {
                "fare_id": rule["fare_id"],
                "route_id": rule["route_id"],
                "origin_id": rule["origin_id"],
                "destination_id": rule["destination_id"],
                "contains_id": rule.get("contains_id", ""),
            }
            self._rules.append(entry)
            if rule["route_id"]:
                self._by_route[rule["route_id"]].append(entry)
            if rule["origin_id"]:
                self._by_origin[rule["origin_id"]].append(entry)

    def get_fare(self, route_id: str, origin_zone: str, dest_zone: str) -> Optional[float]:
        for rule in self._by_route.get(route_id, []):
            if rule["origin_id"] == origin_zone and rule["destination_id"] == dest_zone:
                attr = self._attributes.get(rule["fare_id"])
                if attr:
                    return attr["price"]
        for rule in self._by_route.get(route_id, []):
            if rule["origin_id"] == origin_zone:
                attr = self._attributes.get(rule["fare_id"])
                if attr:
                    return attr["price"]
        for rule in self._by_route.get(route_id, []):
            attr = self._attributes.get(rule["fare_id"])
            if attr:
                return attr["price"]
        return None

    def get_fare_by_id(self, fare_id: str) -> Optional[dict]:
        return self._attributes.get(fare_id)

    def get_fare_amount(self, fare_id: str) -> float:
        attr = self._attributes.get(fare_id)
        return attr["price"] if attr else 0.0

    def get_all_fare_ids(self) -> list:
        return list(self._attributes.keys())

    def statistics(self) -> dict:
        prices = [a["price"] for a in self._attributes.values()]
        return {
            "total_fare_attributes": len(self._attributes),
            "total_fare_rules": len(self._rules),
            "unique_routes_with_fares": len(self._by_route),
            "price_min": min(prices) if prices else 0,
            "price_max": max(prices) if prices else 0,
            "price_avg": round(sum(prices) / len(prices), 2) if prices else 0,
        }

    def validation(self) -> list[str]:
        issues = []
        for rule in self._rules:
            if rule["fare_id"] not in self._attributes:
                issues.append(f"Fare rule references unknown fare_id: {rule['fare_id']}")
        return issues
