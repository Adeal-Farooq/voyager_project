import math, asyncio, httpx
from typing import List, Tuple, Optional

WALK_SPEED = 5.0

class WalkingRouter:
    def __init__(self):
        self._cache = {}

    def _hav(self, lat1, lng1, lat2, lng2):
        R = 6371
        dlat = (lat2 - lat1) * math.pi / 180
        dlng = (lng2 - lng1) * math.pi / 180
        a = math.sin(dlat/2)**2 + math.cos(lat1*math.pi/180) * math.cos(lat2*math.pi/180) * math.sin(dlng/2)**2
        return 2 * R * math.asin(math.sqrt(a))

    def _interpolate(self, lat1, lng1, lat2, lng2, steps=None):
        if steps is None:
            steps = max(4, int(self._hav(lat1, lng1, lat2, lng2) / 0.02))
        return [[lat1 + (lat2 - lat1) * i / steps, lng1 + (lng2 - lng1) * i / steps] for i in range(steps + 1)]

    def _generate_instructions(self, lat1, lng1, lat2, lng2, distance_km, name=""):
        dist_m = round(distance_km * 1000)
        bearing = self._bearing(lat1, lng1, lat2, lng2)
        direction = self._bearing_to_dir(bearing)
        dest_part = f" to {name}" if name else ""
        return f"Walk {direction} for {dist_m}m{dest_part}"

    def _bearing(self, lat1, lng1, lat2, lng2):
        dLng = (lng2 - lng1) * math.pi / 180
        y = math.sin(dLng) * math.cos(lat2 * math.pi / 180)
        x = math.cos(lat1 * math.pi / 180) * math.sin(lat2 * math.pi / 180) - math.sin(lat1 * math.pi / 180) * math.cos(lat2 * math.pi / 180) * math.cos(dLng)
        return (math.atan2(y, x) * 180 / math.pi + 360) % 360

    def _bearing_to_dir(self, bearing):
        dirs = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"]
        return dirs[round(bearing / 45) % 8]

    async def get_walking_path(self, from_lat: float, from_lng: float, to_lat: float, to_lng: float) -> dict:
        cache_key = (round(from_lat, 5), round(from_lng, 5), round(to_lat, 5), round(to_lng, 5))
        if cache_key in self._cache:
            return self._cache[cache_key]

        direct_dist = self._hav(from_lat, from_lng, to_lat, to_lng)
        direct_duration = (direct_dist / WALK_SPEED) * 60

        result = await self._try_osrm(from_lat, from_lng, to_lat, to_lng)

        if not result:
            result = await self._try_graphhopper(from_lat, from_lng, to_lat, to_lng)

        if not result:
            polyline = self._interpolate(from_lat, from_lng, to_lat, to_lng)
            result = {
                "distance_km": round(direct_dist, 3),
                "duration_minutes": round(direct_duration, 1),
                "polyline": polyline,
                "instructions": self._generate_instructions(from_lat, from_lng, to_lat, to_lng, direct_dist),
                "source": "interpolated",
            }

        self._cache[cache_key] = result
        return result

    async def _try_osrm(self, from_lat, from_lng, to_lat, to_lng) -> Optional[dict]:
        try:
            async with httpx.AsyncClient(timeout=3.0) as c:
                url = f"https://router.project-osrm.org/route/v1/walking/{from_lng},{from_lat};{to_lng},{to_lat}?overview=full&steps=true&geometries=geojson"
                resp = await c.get(url)
                if resp.status_code != 200:
                    return None
                data = resp.json()
                if not data.get("routes"):
                    return None
                route = data["routes"][0]
                coords = route["geometry"]["coordinates"]
                polyline = [[c[1], c[0]] for c in coords]
                distance_km = route["distance"] / 1000
                duration_min = route["duration"] / 60
                steps = route.get("legs", [{}])[0].get("steps", [])
                instructions = self._build_osrm_instructions(steps, distance_km)
                return {
                    "distance_km": round(distance_km, 3),
                    "duration_minutes": round(duration_min, 1),
                    "polyline": polyline,
                    "instructions": instructions or self._generate_instructions(from_lat, from_lng, to_lat, to_lng, distance_km),
                    "source": "osrm",
                }
        except:
            return None

    async def _try_graphhopper(self, from_lat, from_lng, to_lat, to_lng) -> Optional[dict]:
        try:
            async with httpx.AsyncClient(timeout=3.0) as c:
                url = f"https://graphhopper.com/api/1/route?point={from_lat},{from_lng}&point={to_lat},{to_lng}&vehicle=foot&locale=en&instructions=true&points_encoded=false"
                resp = await c.get(url)
                if resp.status_code != 200:
                    return None
                data = resp.json()
                if not data.get("paths"):
                    return None
                path = data["paths"][0]
                coords = path["points"]["coordinates"]
                polyline = [[c[1], c[0]] for c in coords]
                distance_km = path["distance"] / 1000
                duration_min = path["time"] / 60000
                instructions = self._build_gh_instructions(path.get("instructions", []))
                return {
                    "distance_km": round(distance_km, 3),
                    "duration_minutes": round(duration_min, 1),
                    "polyline": polyline,
                    "instructions": instructions or self._generate_instructions(from_lat, from_lng, to_lat, to_lng, distance_km),
                    "source": "graphhopper",
                }
        except:
            return None

    def _build_osrm_instructions(self, steps: list, total_dist_km: float) -> str:
        if not steps:
            return ""
        parts = []
        for s in steps[:5]:
            dist = round(s.get("distance", 0))
            if dist < 5:
                continue
            parts.append(f"{s.get('maneuver', {}).get('modifier', 'walk').replace('_', ' ')} {dist}m")
        if parts:
            return "Then ".join(parts[:3])
        return f"Walk {total_dist_km*1000:.0f}m"

    def _build_gh_instructions(self, steps: list) -> str:
        if not steps:
            return ""
        parts = []
        for s in steps[:5]:
            dist = round(s.get("distance", 0))
            if dist < 5:
                continue
            text = s.get("text", "walk")
            parts.append(f"{text} ({dist}m)")
        if parts:
            return " → ".join(parts[:3])
        return ""

    async def get_walking_paths_batch(self, paths: List[Tuple[float, float, float, float]]) -> List[dict]:
        tasks = [self.get_walking_path(lat1, lng1, lat2, lng2) for lat1, lng1, lat2, lng2 in paths]
        return await asyncio.gather(*tasks)

walking_router = WalkingRouter()
