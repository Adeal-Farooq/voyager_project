import math
from typing import Optional, List, Dict, Tuple
from datetime import datetime
from backend.services.gtfs_service import gtfs_loader

def _hav(lat1, lng1, lat2, lng2):
    R = 6371
    dlat = (lat2 - lat1) * math.pi / 180
    dlng = (lng2 - lng1) * math.pi / 180
    a = math.sin(dlat/2)**2 + math.cos(lat1*math.pi/180) * math.cos(lat2*math.pi/180) * math.sin(dlng/2)**2
    return 2 * R * math.asin(math.sqrt(a))

def _time_to_seconds(t: str) -> int:
    parts = t.split(':')
    return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2]) if len(parts) == 3 else 0

def _now_seconds() -> int:
    now = datetime.now()
    return now.hour * 3600 + now.minute * 60 + now.second

class GtfsValidatorV2:
    def __init__(self):
        self._speed_kmh = 18.0

    def resolve_stop(self, name: str) -> Optional[str]:
        return gtfs_loader._resolve_name(name)

    def get_stop_coords(self, name: str) -> Optional[Tuple[float, float]]:
        resolved = self.resolve_stop(name)
        if resolved:
            return gtfs_loader.get_stop_coords(resolved)
        return gtfs_loader.get_stop_coords(name)

    def get_route_shape(self, route_number: str) -> Optional[list]:
        return gtfs_loader.get_shape_path_for_route(route_number)

    def get_stops_on_route(self, route_number: str, max_stops: int = 100) -> List[dict]:
        return gtfs_loader.get_route_stops(route_number, max_stops)

    def get_all_buses_at_stop(self, stop_name: str) -> dict:
        return gtfs_loader.get_all_buses_at_stop(stop_name)

    def get_next_departure(self, route_number: str, stop_name: str,
                           after_seconds: int = None) -> Optional[str]:
        buses = self.get_all_buses_at_stop(stop_name)
        times = buses.get(route_number, [])
        if not times:
            return None
        now_sec = after_seconds if after_seconds is not None else _now_seconds()
        future = [t for t in times if _time_to_seconds(t) >= now_sec]
        return future[0] if future else None

    def get_future_departures(self, route_number: str, stop_name: str,
                              count: int = 5, after_seconds: int = None) -> List[str]:
        buses = self.get_all_buses_at_stop(stop_name)
        times = buses.get(route_number, [])
        if not times:
            return []
        now_sec = after_seconds if after_seconds is not None else _now_seconds()
        future = [t for t in times if _time_to_seconds(t) >= now_sec]
        return future[:count]

    def get_stop_sequence(self, route_number: str, stop_name: str) -> Optional[int]:
        resolved = self.resolve_stop(stop_name)
        stops = self.get_stops_on_route(route_number, 150)
        for i, s in enumerate(stops):
            s_resolved = self.resolve_stop(s["stop_name"])
            if s_resolved and resolved and s_resolved == resolved:
                return i
            if s["stop_name"].lower() == stop_name.lower():
                return i
        return None

    def is_route_active_today(self, route_number: str) -> bool:
        try:
            today = datetime.now().strftime("%A").lower()
            return True
        except:
            return True

    def find_buses_heading_toward_dest(self, stop_name: str,
                                        dest_lat: float, dest_lng: float,
                                        max_routes: int = 30) -> List[dict]:
        resolved = self.resolve_stop(stop_name)
        if not resolved:
            resolved = stop_name
        stop_coords = self.get_stop_coords(resolved)
        if not stop_coords:
            return []

        route_entries = gtfs_loader.get_all_routes_at_stop(stop_name)
        if not route_entries:
            buses = self.get_all_buses_at_stop(stop_name)
            route_nums = list(buses.keys())[:max_routes]
        else:
            route_nums = []
            for entry in route_entries:
                if isinstance(entry, dict):
                    rn = entry.get("route_number", "")
                else:
                    rn = str(entry)
                if rn:
                    route_nums.append(rn)
            route_nums = route_nums[:max_routes]

        result = []
        seen = set()

        for rn in route_nums:
            if rn in seen:
                continue
            seen.add(rn)
            if len(result) >= max_routes:
                break

            shape = self.get_route_shape(rn)
            if not shape or len(shape) < 4:
                continue

            stops = self.get_stops_on_route(rn, 150)
            if not stops:
                continue

            boarding_seq = None
            for i, s in enumerate(stops):
                s_resolved = self.resolve_stop(s["stop_name"])
                if s_resolved and resolved and s_resolved == resolved:
                    boarding_seq = i
                    break
                if s["stop_name"].lower() == stop_name.lower():
                    boarding_seq = i
                    break

            if boarding_seq is None:
                continue

            stops_ahead = stops[boarding_seq + 1:]
            if not stops_ahead:
                continue

            dist_from_stop_to_dest = _hav(stop_coords[0], stop_coords[1], dest_lat, dest_lng)

            best_alighting = None
            max_improvement = -999

            for s in stops_ahead:
                s_resolved = self.resolve_stop(s["stop_name"]) or s["stop_name"]
                s_coords = self.get_stop_coords(s_resolved)
                if not s_coords:
                    continue
                s_to_dest = _hav(s_coords[0], s_coords[1], dest_lat, dest_lng)
                improvement = dist_from_stop_to_dest - s_to_dest
                if improvement > max_improvement:
                    max_improvement = improvement
                    best_alighting = {
                        "stop_name": s["stop_name"],
                        "lat": s_coords[0],
                        "lng": s_coords[1],
                        "dist_to_dest_km": round(s_to_dest, 3),
                        "improvement_km": round(max(improvement, 0), 3),
                        "stop_sequence": boarding_seq + 1 + stops_ahead.index(s),
                    }

            if not best_alighting:
                continue

            departures = self.get_future_departures(rn, resolved, 5)
            if not departures:
                continue

            transit_dist = _hav(stop_coords[0], stop_coords[1],
                                best_alighting["lat"], best_alighting["lng"])

            intermediate = self._get_intermediate_stops(stops, boarding_seq, best_alighting["stop_sequence"])

            fare = max(6, round(self._estimate_fare(transit_dist)))

            result.append({
                "route_number": rn,
                "boarding_stop": stop_name,
                "alighting_stop": best_alighting["stop_name"],
                "alighting_lat": best_alighting["lat"],
                "alighting_lng": best_alighting["lng"],
                "transit_distance_km": round(transit_dist, 3),
                "transit_duration_min": round((transit_dist / self._speed_kmh) * 60, 1),
                "dist_to_dest_km": best_alighting["dist_to_dest_km"],
                "improvement_km": best_alighting["improvement_km"],
                "fare": fare,
                "next_departure": departures[0],
                "departure_times": departures,
                "intermediate_stops": intermediate,
                "total_stops_on_route": len(stops),
                "stop_sequence_index": best_alighting["stop_sequence"],
                "polyline": shape,
            })

        result.sort(key=lambda x: x["improvement_km"], reverse=True)
        return result

    def _get_intermediate_stops(self, stops: List[dict], from_seq: int, to_seq: int) -> List[dict]:
        result = []
        for i in range(from_seq + 1, to_seq):
            if i < len(stops):
                s = stops[i]
                s_resolved = self.resolve_stop(s["stop_name"]) or s["stop_name"]
                s_coords = self.get_stop_coords(s_resolved)
                if s_coords:
                    result.append({
                        "name": s["stop_name"],
                        "lat": s_coords[0],
                        "lng": s_coords[1],
                    })
        return result

    def _estimate_fare(self, distance_km: float) -> float:
        slabs = [
            (2, 6), (3, 8), (4, 10), (5, 12), (6, 14),
            (7, 16), (8, 18), (9, 20), (10, 22), (999, 24),
        ]
        for max_km, fare in slabs:
            if distance_km <= max_km:
                return fare
        return 24

    def build_bus_segment(self, route_number: str, boarding_stop: str,
                           alighting_stop: str, departure_time: str) -> Optional[dict]:
        shape = self.get_route_shape(route_number)
        if not shape:
            return None

        resolved_boarding = self.resolve_stop(boarding_stop)
        resolved_alighting = self.resolve_stop(alighting_stop)

        boarding_coords = self.get_stop_coords(resolved_boarding or boarding_stop)
        alighting_coords = self.get_stop_coords(resolved_alighting or alighting_stop)

        if not boarding_coords or not alighting_coords:
            return None

        transit_dist = _hav(boarding_coords[0], boarding_coords[1],
                            alighting_coords[0], alighting_coords[1])
        transit_duration = (transit_dist / self._speed_kmh) * 60

        dep_sec = _time_to_seconds(departure_time)
        arr_sec = dep_sec + int(transit_duration * 60)
        arr_h = (arr_sec // 3600) % 24
        arr_m = (arr_sec % 3600) // 60

        stops = self.get_stops_on_route(route_number, 150)
        boarding_seq = None
        alighting_seq = None
        for i, s in enumerate(stops):
            s_resolved = self.resolve_stop(s["stop_name"]) or s["stop_name"]
            if s_resolved == resolved_boarding or s["stop_name"].lower() == boarding_stop.lower():
                if boarding_seq is None:
                    boarding_seq = i
            if s_resolved == resolved_alighting or s["stop_name"].lower() == alighting_stop.lower():
                alighting_seq = i

        intermediate = []
        if boarding_seq is not None and alighting_seq is not None:
            intermediate = self._get_intermediate_stops(stops, boarding_seq, alighting_seq)

        return {
            "type": "bus",
            "route_number": route_number,
            "from_name": boarding_stop,
            "to_name": alighting_stop,
            "from_lat": boarding_coords[0],
            "from_lng": boarding_coords[1],
            "to_lat": alighting_coords[0],
            "to_lng": alighting_coords[1],
            "distance_km": round(transit_dist, 3),
            "duration_minutes": round(transit_duration, 1),
            "departure_time": departure_time,
            "arrival_time": f"{arr_h:02d}:{arr_m:02d}",
            "fare": round(self._estimate_fare(transit_dist)),
            "polyline": shape,
            "boarding_stop": boarding_stop,
            "alighting_stop": alighting_stop,
            "intermediate_stops": intermediate,
            "instructions": f"Board bus {route_number} from {boarding_stop}",
        }

gtfs_validator_v2 = GtfsValidatorV2()
