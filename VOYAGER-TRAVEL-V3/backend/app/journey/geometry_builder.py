import asyncio
import math
from typing import List, Optional, Tuple

import httpx

from backend.app.journey.models import JourneySegment, JourneyCoordinate
from backend.app.journey.utils import haversine

OSRM_BASE = "https://router.project-osrm.org"
GRAPHHOPPER_BASE = "https://graphhopper.com/api/1"
TIMEOUT_SEC = 4.0


class GeometryBuilder:
    """Builds real geometry for journey segments.

    - Walking segments: OSRM walking profile (parallel) → fallback to interpolation
    - Bus segments: GTFS shape extraction between boarding and alighting stops
    - Metro segments: GTFS shape or stored metro alignment

    Uses shared httpx.AsyncClient for connection pooling.
    """

    def __init__(self, shape_index=None, stop_index=None, trip_index=None, graphhopper_key: str = ""):
        self.shape_index = shape_index
        self.stop_index = stop_index
        self.trip_index = trip_index
        self.graphhopper_key = graphhopper_key
        self._client = httpx.AsyncClient(timeout=TIMEOUT_SEC)

    async def close(self):
        await self._client.aclose()

    async def build_walking_geometry(self, segment: JourneySegment) -> JourneySegment:
        coords = await self._fetch_walking_route(
            segment.from_lat, segment.from_lng,
            segment.to_lat, segment.to_lng
        )
        if coords:
            segment.polyline = [JourneyCoordinate(lat=c[0], lng=c[1]) for c in coords]
            segment.fallback = False
        else:
            segment.polyline = self._interpolate(
                segment.from_lat, segment.from_lng,
                segment.to_lat, segment.to_lng
            )
            segment.fallback = True
        return segment

    async def build_walking_geometry_batch(self, segments: List[JourneySegment]) -> List[JourneySegment]:
        tasks = [self.build_walking_geometry(s) for s in segments]
        return list(await asyncio.gather(*tasks))

    def build_bus_geometry(self, segment: JourneySegment) -> JourneySegment:
        if not segment.shape_id or not self.shape_index:
            segment.polyline = self._interpolate(
                segment.from_lat, segment.from_lng,
                segment.to_lat, segment.to_lng
            )
            segment.fallback = True
            return segment

        shape_coords = self.shape_index.get_shape_between_stops(
            segment.shape_id,
            segment.from_lat, segment.from_lng,
            segment.to_lat, segment.to_lng
        )
        if shape_coords and len(shape_coords) >= 2:
            segment.polyline = [JourneyCoordinate(lat=c[0], lng=c[1]) for c in shape_coords]
            segment.fallback = False
        else:
            segment.polyline = self._interpolate(
                segment.from_lat, segment.from_lng,
                segment.to_lat, segment.to_lng
            )
            segment.fallback = True
        return segment

    async def _fetch_walking_route(self, from_lat: float, from_lng: float,
                                    to_lat: float, to_lng: float) -> Optional[List[Tuple[float, float]]]:
        result = await self._try_osrm_walking(from_lat, from_lng, to_lat, to_lng)
        if result:
            return result
        if self.graphhopper_key:
            result = await self._try_graphhopper_walking(from_lat, from_lng, to_lat, to_lng)
            if result:
                return result
        return None

    async def _try_osrm_walking(self, from_lat: float, from_lng: float,
                                 to_lat: float, to_lng: float) -> Optional[List[Tuple[float, float]]]:
        try:
            url = (f"{OSRM_BASE}/route/v1/walking/"
                   f"{from_lng},{from_lat};{to_lng},{to_lat}"
                   f"?overview=full&steps=true&geometries=geojson")
            resp = await self._client.get(url)
            if resp.status_code != 200:
                return None
            data = resp.json()
            if data.get("code") != "Ok":
                return None
            route = data["routes"][0]
            coords = route["geometry"]["coordinates"]
            return [(c[1], c[0]) for c in coords]
        except Exception:
            return None

    async def _try_graphhopper_walking(self, from_lat: float, from_lng: float,
                                        to_lat: float, to_lng: float) -> Optional[List[Tuple[float, float]]]:
        if not self.graphhopper_key:
            return None
        try:
            url = (f"{GRAPHHOPPER_BASE}/route"
                   f"?point={from_lat},{from_lng}&point={to_lat},{to_lng}"
                   f"&vehicle=foot&locale=en&key={self.graphhopper_key}"
                   f"&points_encoded=false")
            resp = await self._client.get(url)
            if resp.status_code != 200:
                return None
            data = resp.json()
            if "paths" not in data or not data["paths"]:
                return None
            coords = data["paths"][0]["points"]["coordinates"]
            return [(c[1], c[0]) for c in coords]
        except Exception:
            return None

    def _interpolate(self, from_lat: float, from_lng: float,
                     to_lat: float, to_lng: float, steps: int = 10) -> List[JourneyCoordinate]:
        points = []
        for i in range(steps + 1):
            frac = i / steps
            lat = from_lat + (to_lat - from_lat) * frac
            lng = from_lng + (to_lng - from_lng) * frac
            points.append(JourneyCoordinate(lat=lat, lng=lng))
        return points

    def validate_segment(self, segment: JourneySegment) -> dict:
        errors = []
        coords = segment.polyline
        point_count = len(coords) if coords else 0

        if segment.segment_type in ("walk", "transfer_walk", "dest_walk"):
            if not segment.fallback and point_count < 2:
                errors.append("Walking geometry has fewer than 2 points")
            elif segment.fallback and point_count < 2:
                errors.append("Interpolated walking geometry has fewer than 2 points")
        elif segment.segment_type == "bus":
            if segment.fallback and point_count < 2:
                errors.append("Fallback bus geometry has fewer than 2 points")
            if not segment.fallback and point_count < 2:
                errors.append("Bus geometry missing or invalid (no shape match)")

        if point_count >= 2:
            first = coords[0]
            last = coords[-1]
            if hasattr(first, "lat"):
                f_lat, f_lng = first.lat, first.lng
            else:
                f_lat, f_lng = first["lat"], first["lng"]
            if hasattr(last, "lat"):
                t_lat, t_lng = last.lat, last.lng
            else:
                t_lat, t_lng = last["lat"], last["lng"]

            if abs(f_lat - segment.from_lat) > 0.01 or abs(f_lng - segment.from_lng) > 0.01:
                errors.append("First geometry point does not match segment origin")
            if abs(t_lat - segment.to_lat) > 0.01 or abs(t_lng - segment.to_lng) > 0.01:
                errors.append("Last geometry point does not match segment destination")

            seen = set()
            for pt in coords:
                if hasattr(pt, "lat"):
                    key = (round(pt.lat, 5), round(pt.lng, 5))
                else:
                    key = (round(pt["lat"], 5), round(pt["lng"], 5))
                if key in seen:
                    errors.append("Duplicate consecutive coordinate")
                    break
                seen.add(key)

            total_length = 0.0
            for i in range(point_count - 1):
                if hasattr(coords[i], "lat"):
                    d = haversine(coords[i].lat, coords[i].lng, coords[i + 1].lat, coords[i + 1].lng)
                else:
                    d = haversine(coords[i]["lat"], coords[i]["lng"], coords[i + 1]["lat"], coords[i + 1]["lng"])
                total_length += d
            if total_length < 0.01:
                errors.append("Zero-length geometry")
            if total_length > segment.distance_km * 5 + 1:
                errors.append(f"Geometry length ({total_length:.3f}km) too large vs segment distance ({segment.distance_km:.3f}km)")

        return {
            "segment_id": segment.segment_id,
            "segment_type": segment.segment_type,
            "has_geometry": point_count >= 2,
            "point_count": point_count,
            "is_fallback": segment.fallback,
            "geometry_valid": len(errors) == 0,
            "errors": errors,
        }
