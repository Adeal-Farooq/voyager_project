import math
from collections import defaultdict
from typing import List, Dict, Optional, Tuple, Set
from datetime import date, datetime

from backend.routing.models import RoutingRequest
from backend.routing.utils import haversine, time_to_seconds, seconds_to_time_short, now_seconds
from backend.routing.walking_connector import WalkingConnector

from backend.gtfs.trip_index import get_trip_ids_by_service_cached

INF = float("inf")


class RaptorRouter:
    """Round-based public transit routing (RAPTOR) using GTFS indexes.

    Operates in rounds:
      Round 0: Source -> walking-reachable stops
      Round 1: Transit from Round 0 stops
      Round k: Transit + transfers from Round k-1 stops

    Uses pre-indexed stop sequence lookups for O(1) inner-loop performance.
    """

    def __init__(self, gtfs_index, walking_connector: WalkingConnector = None):
        self.idx = gtfs_index
        self.walking = walking_connector or WalkingConnector(gtfs_index.stop)
        self._active_trip_cache = {}

    def plan(self, request: RoutingRequest) -> List[dict]:
        dep_sec = request.departure_time_sec if request.departure_time_sec > 0 else now_seconds()
        dep_sec = max(dep_sec, now_seconds())

        query_date = self._resolve_date(request.date_str)
        max_rounds = request.max_transfers + 1

        active_trip_ids = self._get_active_trips(query_date)

        source_stops = self.walking.connect_source(request.source_lat, request.source_lng)
        if not source_stops:
            source_stops = self._fallback_nearby_stops(request.source_lat, request.source_lng)

        source_stop_ids = [s["stop_id"] for s in source_stops]
        source_stop_set = set(source_stop_ids)

        dest_walkable = self._find_dest_walkable_stops(request.dest_lat, request.dest_lng)

        best_arrival = [defaultdict(lambda: INF) for _ in range(max_rounds + 1)]
        best_trip = [defaultdict(lambda: None) for _ in range(max_rounds + 1)]
        best_board_stop = [defaultdict(lambda: None) for _ in range(max_rounds + 1)]
        best_alight_stop = [defaultdict(lambda: None) for _ in range(max_rounds + 1)]

        for s in source_stops:
            arrival = dep_sec + s["walk_duration_min"] * 60
            best_arrival[0][s["stop_id"]] = arrival

        if not source_stop_ids:
            return []

        for k in range(1, max_rounds + 1):
            best_arrival[k] = defaultdict(lambda: INF, best_arrival[k - 1])
            marked = self._get_marked_stops(best_arrival[k - 1], source_stop_set)

            for stop_id in marked:
                arrival_at_stop = best_arrival[k - 1].get(stop_id, INF)
                if arrival_at_stop == INF:
                    continue

                stop_entries = self.idx.trip_by_stop.lookup(stop_id)
                if not stop_entries:
                    continue

                for entry in stop_entries:
                    trip_id = entry["trip_id"]
                    if trip_id not in active_trip_ids:
                        continue
                    if entry["pickup_type"] == 1:
                        continue
                    if entry["departure_sec"] < arrival_at_stop:
                        continue

                    board_seq = entry["stop_sequence"]
                    stop_at_seq = self.idx.trip.get_stop_by_sequence(trip_id, board_seq)
                    if not stop_at_seq:
                        continue

                    dep_from_stop = max(stop_at_seq["departure_sec"], arrival_at_stop)

                    onward = self.idx.trip.get_stops(trip_id)
                    for onward_stop in onward:
                        if onward_stop["stop_sequence"] <= board_seq:
                            continue
                        onward_id = onward_stop["stop_id"]
                        onward_arrival = onward_stop["arrival_sec"]
                        if onward_arrival < best_arrival[k][onward_id]:
                            best_arrival[k][onward_id] = onward_arrival
                            best_trip[k][onward_id] = trip_id
                            best_board_stop[k][onward_id] = stop_id
                            best_alight_stop[k][onward_id] = onward_id

            newly_reached = self._get_newly_reached(best_arrival[k], best_arrival[k - 1])
            for stop_id in newly_reached:
                transfer_stops = self.walking.find_transfer_stops(stop_id, source_stop_ids)
                for ts in transfer_stops:
                    to_id = ts["to_stop_id"]
                    transfer_walk_sec = ts["walk_duration_min"] * 60
                    min_transfer = self.idx.transfer.get_min_transfer_time(stop_id, to_id)
                    total_wait = transfer_walk_sec + min_transfer
                    candidate = best_arrival[k][stop_id] + total_wait
                    if candidate < best_arrival[k][to_id]:
                        best_arrival[k][to_id] = candidate

            if self._destination_reached(best_arrival[k], dest_walkable, request):
                break

        raw_journeys = self._extract_journeys(
            best_arrival, best_trip, best_board_stop, best_alight_stop,
            dest_walkable, request, active_trip_ids, source_stops, max_rounds,
            source_stop_set
        )

        return raw_journeys

    def _resolve_date(self, date_str: str) -> date:
        if date_str:
            try:
                return datetime.strptime(date_str, "%Y%m%d").date()
            except ValueError:
                pass
        return date.today()

    def _get_active_trips(self, query_date: date) -> set:
        if self.idx.calendar:
            cache_key = query_date.isoformat()
            if cache_key in self._active_trip_cache:
                return self._active_trip_cache[cache_key]
            active_services = self.idx.calendar.get_active_service_ids(query_date)
            active = set()
            cached_active = get_trip_ids_by_service_cached(next(iter(active_services), ""))
            if cached_active:
                for sid in active_services:
                    active.update(get_trip_ids_by_service_cached(sid))
            else:
                for trip_id in self.idx.trip.get_all_trip_ids():
                    t = self.idx.trip.lookup(trip_id)
                    if t and t.get("service_id") in active_services:
                        active.add(trip_id)
            self._active_trip_cache[cache_key] = active
            return active
        return set(self.idx.trip.get_all_trip_ids())

    def _fallback_nearby_stops(self, lat: float, lng: float) -> List[dict]:
        raw = self.idx.stop.find_nearby(lat, lng, 2.0, max_results=30)
        enriched = []
        for s in raw:
            dist = s.get("distance_km", haversine(lat, lng, s["lat"], s["lng"]))
            enriched.append({
                "stop_id": s["stop_id"],
                "stop_name": s["stop_name"],
                "lat": s["lat"],
                "lng": s["lng"],
                "distance_km": round(dist, 3),
                "walk_duration_min": round((dist / 5.0) * 60, 1),
            })
        return enriched

    def _find_dest_walkable_stops(self, dest_lat: float, dest_lng: float) -> dict:
        walkable = {}
        nearby = self.idx.stop.find_nearby(dest_lat, dest_lng, self.walking.max_walk_km, max_results=100)
        for s in nearby:
            dist = s.get("distance_km", haversine(dest_lat, dest_lng, s["lat"], s["lng"]))
            if dist <= self.walking.max_walk_km:
                walkable[s["stop_id"]] = {
                    "stop_id": s["stop_id"],
                    "stop_name": s["stop_name"],
                    "distance_km": round(dist, 3),
                    "walk_duration_min": round((dist / 5.0) * 60, 1),
                }
        return walkable

    def _get_marked_stops(self, round_arrival: dict, source_set: set) -> set:
        marked = set()
        for sid, arr in round_arrival.items():
            if arr != INF:
                marked.add(sid)
        for sid in source_set:
            if sid not in marked and sid in round_arrival and round_arrival[sid] != INF:
                marked.add(sid)
        return marked

    def _get_newly_reached(self, current: dict, previous: dict) -> set:
        new = set()
        for sid, arr in current.items():
            if sid not in previous or previous.get(sid, INF) == INF:
                if arr != INF:
                    new.add(sid)
        return new

    def _destination_reached(self, round_arrival: dict, dest_walkable: dict, request: RoutingRequest) -> bool:
        for stop_id, arr in round_arrival.items():
            if arr == INF:
                continue
            if stop_id in dest_walkable:
                return True
        return False

    def _extract_journeys(self, best_arrival, best_trip, best_board_stop,
                          best_alight_stop, dest_walkable, request, active_trip_ids,
                          source_stops, max_rounds, source_stop_set) -> List[dict]:
        candidates = []

        for k in range(max_rounds + 1):
            for stop_id, arrival_sec in best_arrival[k].items():
                if arrival_sec == INF:
                    continue
                if stop_id not in dest_walkable:
                    continue

                walk_info = dest_walkable[stop_id]
                total_duration = (arrival_sec - request.departure_time_sec) / 60 + walk_info["walk_duration_min"]

                path = self._backtrack(
                    stop_id, k, best_arrival, best_trip, best_board_stop, best_alight_stop,
                    active_trip_ids, source_stops, dest_walkable, request
                )
                if path:
                    candidates.append({
                        "path": path,
                        "transfers": k,
                        "total_duration_min": round(total_duration, 1),
                        "alight_stop_id": stop_id,
                    })

        if not candidates and source_stops:
            direct_walk = self._try_direct_walk(request)
            if direct_walk:
                candidates.append(direct_walk)

        candidates.sort(key=lambda x: x["total_duration_min"])
        return candidates[:10]

    def _try_direct_walk(self, request: RoutingRequest) -> Optional[dict]:
        dist = haversine(request.source_lat, request.source_lng, request.dest_lat, request.dest_lng)
        if dist <= request.max_walk_km:
            dur = (dist / 5.0) * 60
            return {
                "path": [self._make_walk_segment(request, dist, dur)],
                "transfers": 0,
                "total_duration_min": round(dur, 1),
                "alight_stop_id": None,
            }
        return None

    def _backtrack(self, final_stop_id: str, final_round: int,
                   best_arrival, best_trip, best_board_stop, best_alight_stop,
                   active_trip_ids, source_stops, dest_walkable, request) -> Optional[List[dict]]:
        segments = []
        current_stop = final_stop_id
        walking_total = 0.0

        if current_stop in dest_walkable:
            wi = dest_walkable[current_stop]
            walking_total += wi["distance_km"]
            segments.append(self._make_walk_segment(
                from_name=self.idx.stop.get_name(current_stop),
                to_name=request.dest_name,
                from_lat=self.idx.stop.lookup(current_stop)["lat"],
                from_lng=self.idx.stop.lookup(current_stop)["lng"],
                to_lat=request.dest_lat,
                to_lng=request.dest_lng,
                distance_km=wi["distance_km"],
                duration_min=wi["walk_duration_min"],
            ))

        for k in range(final_round, 0, -1):
            trip_id = best_trip[k].get(current_stop)
            if trip_id is None:
                break

            board_stop_id = best_board_stop[k].get(current_stop)
            alight_stop_id = best_alight_stop[k].get(current_stop)
            if not board_stop_id or not alight_stop_id:
                break

            board_stop = self.idx.stop.lookup(board_stop_id)
            alight_stop = self.idx.stop.lookup(alight_stop_id)
            if not board_stop or not alight_stop:
                break

            trip_info = self.idx.trip.lookup(trip_id)
            route_id = trip_info["route_id"] if trip_info else ""
            route_num = self.idx.route.get_short_name(route_id) if route_id else ""

            board_seq = self.idx.trip.get_stop_sequence(trip_id, board_stop_id)
            alight_seq = self.idx.trip.get_stop_sequence(trip_id, alight_stop_id)

            dep_time = best_arrival[k].get(current_stop, 0)
            if board_seq is not None and alight_seq is not None:
                dep_time = best_arrival[k][board_stop_id] if board_stop_id in best_arrival[k] else 0

            arr_time = best_arrival[k][current_stop]

            intermediate = self._get_intermediate_stops(trip_id, board_seq, alight_seq)

            transit_dist = haversine(board_stop["lat"], board_stop["lng"],
                                     alight_stop["lat"], alight_stop["lng"])
            transit_dur = (arr_time - dep_time) / 60 if arr_time > dep_time else (transit_dist / 18.0) * 60

            segments.append({
                "type": "bus",
                "from_name": board_stop["stop_name"],
                "to_name": alight_stop["stop_name"],
                "from_lat": board_stop["lat"],
                "from_lng": board_stop["lng"],
                "to_lat": alight_stop["lat"],
                "to_lng": alight_stop["lng"],
                "distance_km": round(transit_dist, 3),
                "duration_minutes": round(transit_dur, 1),
                "fare": self._estimate_fare(transit_dist),
                "departure_time": seconds_to_time_short(int(dep_time)),
                "arrival_time": seconds_to_time_short(int(arr_time)),
                "polyline": [],
                "route_number": route_num,
                "boarding_stop": board_stop_id,
                "alighting_stop": alight_stop_id,
                "instructions": f"Board {route_num} from {board_stop['stop_name']}",
                "intermediate_stops": intermediate,
                "trip_id": trip_id,
            })

            walk_before = self._find_walk_to_stop(board_stop_id, source_stops, request, walking_total)
            if walk_before:
                if k == 1 or (k > 1 and best_trip[k - 1].get(board_stop_id) is None):
                    segments.append(walk_before)

            current_stop = board_stop_id

        segments.reverse()
        return segments

    def _make_walk_segment(self, from_name="", to_name="", from_lat=0, from_lng=0,
                           to_lat=0, to_lng=0, distance_km=0, duration_min=0):
        return {
            "type": "walk",
            "from_name": from_name,
            "to_name": to_name,
            "from_lat": from_lat,
            "from_lng": from_lng,
            "to_lat": to_lat,
            "to_lng": to_lng,
            "distance_km": round(distance_km, 3),
            "duration_minutes": round(duration_min, 1),
            "fare": 0,
            "departure_time": "",
            "arrival_time": "",
            "polyline": [],
            "route_number": None,
            "boarding_stop": None,
            "alighting_stop": None,
            "instructions": f"Walk {distance_km*1000:.0f}m",
            "intermediate_stops": [],
            "trip_id": None,
        }

    def _find_walk_to_stop(self, stop_id: str, source_stops: List[dict],
                           request: RoutingRequest, walking_total: float) -> Optional[dict]:
        for s in source_stops:
            if s["stop_id"] == stop_id:
                return self._make_walk_segment(
                    from_name=request.source_name,
                    to_name=s["stop_name"],
                    from_lat=request.source_lat,
                    from_lng=request.source_lng,
                    to_lat=s["lat"],
                    to_lng=s["lng"],
                    distance_km=s["distance_km"],
                    duration_min=s["walk_duration_min"],
                )
        return None

    def _get_intermediate_stops(self, trip_id: str, from_seq: int, to_seq: int) -> list:
        stops = self.idx.trip.get_stops_between(trip_id, from_seq, to_seq)
        result = []
        for st in stops:
            stop = self.idx.stop.lookup(st["stop_id"])
            if stop:
                result.append({
                    "name": stop["stop_name"],
                    "lat": stop["lat"],
                    "lng": stop["lng"],
                })
        return result

    def _estimate_fare(self, distance_km: float) -> float:
        slabs = [(2, 6), (3, 8), (4, 10), (5, 12), (6, 14),
                 (7, 16), (8, 18), (9, 20), (10, 22), (999, 24)]
        for max_km, fare in slabs:
            if distance_km <= max_km:
                return float(fare)
        return 24.0
