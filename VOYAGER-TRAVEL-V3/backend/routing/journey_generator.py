from typing import List, Optional

from backend.routing.models import RoutingRequest, Journey, RoutingSegment, JourneyScores
from backend.routing.raptor_router import RaptorRouter
from backend.routing.utils import haversine, walk_duration_minutes
from backend.routing.walking_connector import WalkingConnector


class JourneyGenerator:
    """Generates multiple journey alternatives using configurable strategies.

    Phase 2 strategies:
      - RAPTOR-Balanced: default RAPTOR output, time sorted
      - RAPTOR-Fastest: heavy time weight
      - RAPTOR-Cheapest: heavy cost weight
      - RAPTOR-LowWalk: penalises walking-heavy journeys
      - Walk-Only: direct walking when feasible
    """

    def __init__(self, gtfs_index):
        self.gtfs_index = gtfs_index
        self.walking = WalkingConnector(gtfs_index.stop)
        self.router = RaptorRouter(gtfs_index, self.walking)

    def generate(self, request: RoutingRequest) -> List[Journey]:
        journeys = []

        raw = self.router.plan(request)
        if not raw:
            return journeys

        for r in raw:
            j = self._raw_to_journey(r, "RAPTOR-Balanced")
            if j:
                journeys.append(j)

        sorted_by_duration = sorted(raw, key=lambda x: x["total_duration_min"])
        for i, r in enumerate(sorted_by_duration[:3]):
            j = self._raw_to_journey(r, "RAPTOR-Fastest")
            if j:
                journeys.append(j)

        if request.budget is not None:
            cheap = [r for r in raw if self._estimate_path_fare(r.get("path", [])) <= request.budget]
            cheap.sort(key=lambda x: self._estimate_path_fare(x.get("path", [])))
            for i, r in enumerate(cheap[:3]):
                j = self._raw_to_journey(r, "RAPTOR-Cheapest")
                if j:
                    journeys.append(j)

        low_walk = [r for r in raw if self._path_walking_distance(r.get("path", [])) < 0.5]
        low_walk.sort(key=lambda x: self._path_walking_distance(x.get("path", [])))
        for i, r in enumerate(low_walk[:3]):
            j = self._raw_to_journey(r, "RAPTOR-LowWalk")
            if j:
                journeys.append(j)

        walk_only = self._build_walk_only(request)
        if walk_only:
            journeys.append(walk_only)

        return journeys

    def _raw_to_journey(self, raw: dict, strategy: str) -> Optional[Journey]:
        path = raw.get("path", [])
        if not path:
            return None

        segments = []
        total_fare = 0.0
        total_duration = 0.0
        total_distance = 0.0
        total_walking = 0.0
        total_waiting = 0.0
        transfers = 0

        for seg in path:
            start_lat = seg.get("from_lat", 0)
            start_lng = seg.get("from_lng", 0)
            end_lat = seg.get("to_lat", 0)
            end_lng = seg.get("to_lng", 0)

            if seg["type"] == "walk":
                dist = seg.get("distance_km", haversine(start_lat, start_lng, end_lat, end_lng))
                dur = seg.get("duration_minutes", walk_duration_minutes(dist))
                total_walking += dist
            else:
                dist = seg.get("distance_km", haversine(start_lat, start_lng, end_lat, end_lng))
                dur = seg.get("duration_minutes", dist / 18.0 * 60)
                wait = seg.get("waiting_minutes", 4.0)
                total_waiting += wait
                dur += wait
                transfers += 1

            total_distance += dist
            total_duration += dur

            seg_obj = RoutingSegment(
                type=seg["type"],
                from_name=seg.get("from_name", ""),
                to_name=seg.get("to_name", ""),
                from_lat=seg.get("from_lat", 0),
                from_lng=seg.get("from_lng", 0),
                to_lat=seg.get("to_lat", 0),
                to_lng=seg.get("to_lng", 0),
                distance_km=dist,
                duration_minutes=dur,
                fare=seg.get("fare", 0),
                departure_time=seg.get("departure_time", ""),
                arrival_time=seg.get("arrival_time", ""),
                route_number=seg.get("route_number"),
                boarding_stop_id=seg.get("boarding_stop"),
                alighting_stop_id=seg.get("alighting_stop"),
                instructions=seg.get("instructions", ""),
                intermediate_stops=seg.get("intermediate_stops", []),
                waiting_minutes=seg.get("waiting_minutes", 0),
            )
            total_fare += seg.get("fare", 0)
            segments.append(seg_obj)

        j = Journey(
            strategy=strategy,
            segments=segments,
            total_fare=round(total_fare, 2),
            total_duration_minutes=round(total_duration, 1),
            total_distance_km=round(total_distance, 3),
            total_walking_km=round(total_walking, 3),
            total_waiting_minutes=round(total_waiting, 1),
            transfers=max(0, transfers - 1),
        )
        return j

    def _build_walk_only(self, request: RoutingRequest) -> Optional[Journey]:
        dist = haversine(request.source_lat, request.source_lng, request.dest_lat, request.dest_lng)
        if dist > request.max_walk_km:
            return None
        dur = walk_duration_minutes(dist)
        seg = RoutingSegment(
            type="walk",
            from_name=request.source_name,
            to_name=request.dest_name,
            from_lat=request.source_lat,
            from_lng=request.source_lng,
            to_lat=request.dest_lat,
            to_lng=request.dest_lng,
            distance_km=dist,
            duration_minutes=round(dur, 1),
            instructions=f"Walk {dist*1000:.0f}m",
        )
        return Journey(
            strategy="Walk-Only",
            segments=[seg],
            total_fare=0,
            total_duration_minutes=round(dur, 1),
            total_distance_km=round(dist, 3),
            total_walking_km=round(dist, 3),
            transfers=0,
        )

    def _estimate_path_fare(self, path: list) -> float:
        return sum(s.get("fare", 0) for s in path)

    def _path_walking_distance(self, path: list) -> float:
        return sum(s.get("distance_km", 0) for s in path if s.get("type") == "walk")
