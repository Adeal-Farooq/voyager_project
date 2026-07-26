import math
from typing import List, Optional
from backend.routing.utils import haversine, walk_duration_minutes


class WalkingConnector:
    """Computes walking connections between locations and stops.

    In Phase 2, this only computes logical walking connections
    (stop_id + distance). Full walking geometry comes later.
    """

    def __init__(self, stop_index, max_walk_km: float = 1.0, max_transfer_walk_km: float = 0.8):
        self.stop_index = stop_index
        self.max_walk_km = max_walk_km
        self.max_transfer_walk_km = max_transfer_walk_km

    def find_nearby_stops(self, lat: float, lng: float, radius_km: float = None) -> List[dict]:
        if radius_km is None:
            radius_km = self.max_walk_km
        return self.stop_index.find_nearby(lat, lng, radius_km, max_results=100)

    def connect_source(self, lat: float, lng: float) -> List[dict]:
        stops = self.find_nearby_stops(lat, lng)
        connections = []
        for s in stops:
            dist = haversine(lat, lng, s["lat"], s["lng"])
            if dist <= self.max_walk_km and dist > 0.01:
                connections.append({
                    "stop_id": s["stop_id"],
                    "stop_name": s["stop_name"],
                    "lat": s["lat"],
                    "lng": s["lng"],
                    "distance_km": round(dist, 3),
                    "walk_duration_min": round(walk_duration_minutes(dist), 1),
                })
        connections.sort(key=lambda x: x["distance_km"])
        return connections

    def connect_destination(self, stops: List[dict], dest_lat: float, dest_lng: float,
                             radius_km: float = None) -> dict:
        if radius_km is None:
            radius_km = self.max_walk_km
        result = {}
        for s in stops:
            sid = s["stop_id"] if isinstance(s, dict) else s
            stop = self.stop_index.lookup(sid) if isinstance(sid, str) else None
            if not stop:
                continue
            dist = haversine(stop["lat"], stop["lng"], dest_lat, dest_lng)
            if dist <= radius_km:
                result[sid] = {
                    "stop_id": sid,
                    "distance_km": round(dist, 3),
                    "walk_duration_min": round(walk_duration_minutes(dist), 1),
                }
        return result

    def find_transfer_stops(self, stop_id: str, all_stops: List[str]) -> List[dict]:
        stop = self.stop_index.lookup(stop_id)
        if not stop:
            return []
        transfers = []
        for other_id in all_stops:
            if other_id == stop_id:
                continue
            other = self.stop_index.lookup(other_id)
            if not other:
                continue
            dist = haversine(stop["lat"], stop["lng"], other["lat"], other["lng"])
            if 0.05 < dist <= self.max_transfer_walk_km:
                transfers.append({
                    "from_stop_id": stop_id,
                    "to_stop_id": other_id,
                    "distance_km": round(dist, 3),
                    "walk_duration_min": round(walk_duration_minutes(dist), 1),
                })
        return transfers
