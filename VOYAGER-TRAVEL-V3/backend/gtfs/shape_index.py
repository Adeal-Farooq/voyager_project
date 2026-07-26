import math
from typing import Optional, List, Tuple


class ShapeIndex:
    """Index of all GTFS shapes, keyed by shape_id.

    Stores complete geometry as ordered coordinate lists.
    Provides full shape retrieval and trimmed shape between stops.
    """

    def __init__(self):
        self._shapes = {}
        self._shape_count = 0
        self._total_points = 0
        self._length_cache = {}

    def build(self, shapes_data: dict):
        self._shapes = {}
        self._length_cache = {}
        total = 0
        for shape_id, points in shapes_data.items():
            coords = [(p["lat"], p["lng"]) for p in points]
            self._shapes[shape_id] = coords
            total += len(coords)
        self._shape_count = len(self._shapes)
        self._total_points = total

    def lookup(self, shape_id: str) -> Optional[List[Tuple[float, float]]]:
        return self._shapes.get(shape_id)

    def get_full_shape(self, shape_id: str) -> list:
        return self._shapes.get(shape_id, [])

    def get_shape_between_stops(self, shape_id: str,
                                 stop_a_lat: float, stop_a_lng: float,
                                 stop_b_lat: float, stop_b_lng: float) -> list:
        """Returns the portion of the shape between two stop coordinates."""
        coords = self._shapes.get(shape_id)
        if not coords or len(coords) < 2:
            return []

        idx_a = self._nearest_shape_point(shape_id, stop_a_lat, stop_a_lng)
        idx_b = self._nearest_shape_point(shape_id, stop_b_lat, stop_b_lng)

        if idx_a is None or idx_b is None:
            return []

        if idx_a < idx_b:
            return coords[idx_a: idx_b + 1]
        else:
            return list(reversed(coords[idx_b: idx_a + 1]))

    def _nearest_shape_point(self, shape_id: str, lat: float, lng: float) -> Optional[int]:
        coords = self._shapes.get(shape_id)
        if not coords:
            return None
        best_idx = 0
        best_dist = float("inf")
        for i, (slat, slng) in enumerate(coords):
            d = (slat - lat) ** 2 + (slng - lng) ** 2
            if d < best_dist:
                best_dist = d
                best_idx = i
        return best_idx

    def nearest_shape_point(self, shape_id: str, lat: float, lng: float) -> Optional[Tuple[float, float]]:
        idx = self._nearest_shape_point(shape_id, lat, lng)
        if idx is not None:
            return self._shapes[shape_id][idx]
        return None

    def get_shape_length_km(self, shape_id: str) -> float:
        if not self._length_cache:
            warm_shape_length_cache(self)
        return self._length_cache.get(shape_id, 0.0)

    def _compute_length_km(self, shape_id: str) -> float:
        coords = self._shapes.get(shape_id)
        if not coords or len(coords) < 2:
            return 0.0
        total = 0.0
        R = 6371
        for i in range(len(coords) - 1):
            lat1, lng1 = coords[i]
            lat2, lng2 = coords[i + 1]
            dlat = (lat2 - lat1) * math.pi / 180
            dlng = (lng2 - lng1) * math.pi / 180
            a = math.sin(dlat / 2) ** 2 + math.cos(lat1 * math.pi / 180) * math.cos(lat2 * math.pi / 180) * math.sin(dlng / 2) ** 2
            total += 2 * R * math.asin(math.sqrt(a))
        return total

    def has_shape(self, shape_id: str) -> bool:
        return shape_id in self._shapes

    def statistics(self) -> dict:
        lengths = [len(v) for v in self._shapes.values()]
        avg_points = self._total_points / self._shape_count if self._shape_count else 0
        return {
            "total_shapes": self._shape_count,
            "total_points": self._total_points,
            "avg_points_per_shape": round(avg_points, 1),
            "min_points": min(lengths) if lengths else 0,
            "max_points": max(lengths) if lengths else 0,
        }

    def validation(self) -> list[str]:
        issues = []
        for shape_id, coords in self._shapes.items():
            if len(coords) < 2:
                issues.append(f"Shape {shape_id} has fewer than 2 points ({len(coords)})")
            for lat, lng in coords:
                if not (-90 <= lat <= 90) or not (-180 <= lng <= 180):
                    issues.append(f"Shape {shape_id} has invalid coordinate ({lat}, {lng})")
        return issues


def warm_shape_length_cache(shape_index: ShapeIndex):
    if shape_index._length_cache:
        return
    for shape_id in shape_index._shapes:
        shape_index._length_cache[shape_id] = shape_index._compute_length_km(shape_id)
