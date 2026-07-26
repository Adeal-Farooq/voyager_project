"""Grid-based spatial index for fast nearby-stop lookups.
Replaces O(n) full scans with O(cell_count) grid lookups.
No external dependencies required (unlike rtree-based SpatialIndex).
"""
import math
from typing import List, Optional, Tuple


def _haversine(lat1, lng1, lat2, lng2):
    R = 6371
    dlat = (lat2 - lat1) * math.pi / 180
    dlng = (lng2 - lng1) * math.pi / 180
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1 * math.pi / 180) * math.cos(lat2 * math.pi / 180) * math.sin(dlng / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


class GridSpatialIndex:
    """Grid-based spatial index using fixed-size cells.

    For Bengaluru (~13deg N): cell_size_deg=0.02 gives ~2.2km cells.
    With 5,077 stops over ~0.2deg extent => 10x10 grid => ~50 stops/cell avg.
    Nearby query checks 9 cells => ~450 candidates vs 5,077 full scan (11x faster).
    """

    def __init__(self, cell_size_deg: float = 0.02):
        self._cell_size = cell_size_deg
        self._grid = {}
        self._items = []
        self._built = False

    def build(self, items: list, lat_key: str = "lat", lng_key: str = "lng"):
        self._grid = {}
        self._items = list(items)
        self._lat_key = lat_key
        self._lng_key = lng_key
        for i, item in enumerate(self._items):
            lat = item[lat_key]
            lng = item[lng_key]
            cx, cy = self._cell_coords(lat, lng)
            key = (cx, cy)
            if key not in self._grid:
                self._grid[key] = []
            self._grid[key].append(i)
        self._built = True

    def query(self, lat: float, lng: float, radius_km: float, max_results: int = 50) -> list:
        if not self._built:
            return []
        cx, cy = self._cell_coords(lat, lng)
        dlat_cells = max(1, int(math.ceil(radius_km / 111.0 / self._cell_size)))
        dlng_cells = max(1, int(math.ceil(radius_km / (111.0 * math.cos(lat * math.pi / 180)) / self._cell_size)))

        candidate_indices = set()
        for dx in range(-dlat_cells, dlat_cells + 1):
            for dy in range(-dlng_cells, dlng_cells + 1):
                cell = self._grid.get((cx + dx, cy + dy))
                if cell:
                    candidate_indices.update(cell)

        results = []
        for i in candidate_indices:
            item = self._items[i]
            dist = _haversine(lat, lng, item[self._lat_key], item[self._lng_key])
            if dist <= radius_km:
                entry = {**item, "distance_km": round(dist, 3)}
                results.append(entry)

        results.sort(key=lambda x: x["distance_km"])
        return results[:max_results]

    def count(self) -> int:
        return len(self._items)

    def _cell_coords(self, lat: float, lng: float) -> Tuple[int, int]:
        cx = int(math.floor(lng / self._cell_size))
        cy = int(math.floor(lat / self._cell_size))
        return (cx, cy)
