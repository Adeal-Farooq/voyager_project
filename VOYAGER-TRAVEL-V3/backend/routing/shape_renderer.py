from typing import List
from backend.routing.models import Journey, RoutingSegment
from backend.routing.utils import haversine


class ShapeRenderer:
    """Generates polyline geometry for journey segments.

    Phase 2:
      - For walking segments: generates a simple straight-line polyline
        (walking path approximation)
      - For transit segments: interpolates between stop coordinates
        to produce a bus-route-like polyline

    Future: use GTFS shapes.txt for precise route geometry.
    """

    def __init__(self, stop_index=None):
        self.stop_index = stop_index

    def render(self, journey: Journey) -> Journey:
        for seg in journey.segments:
            if seg.type == "walk":
                seg.polyline = self._render_walking(seg)
            else:
                seg.polyline = self._render_transit(seg)
        return journey

    def _render_walking(self, seg: RoutingSegment) -> List:
        points = []
        steps = 5
        for i in range(steps + 1):
            frac = i / steps
            lat = seg.from_lat + (seg.to_lat - seg.from_lat) * frac
            lng = seg.from_lng + (seg.to_lng - seg.from_lng) * frac
            points.append({"lat": round(lat, 6), "lng": round(lng, 6)})
        return points

    def _render_transit(self, seg: RoutingSegment) -> List:
        points = []
        from_ll = (seg.from_lat, seg.from_lng)
        to_ll = (seg.to_lat, seg.to_lng)

        if seg.intermediate_stops:
            waypoints = [from_ll]
            for st in seg.intermediate_stops:
                if "lat" in st and "lng" in st:
                    waypoints.append((st["lat"], st["lng"]))
            if waypoints[-1] != to_ll:
                waypoints.append(to_ll)

            for i in range(len(waypoints) - 1):
                p1 = waypoints[i]
                p2 = waypoints[i + 1]
                steps = max(2, int(haversine(p1[0], p1[1], p2[0], p2[1]) / 0.1))
                for j in range(steps):
                    frac = j / steps
                    lat = p1[0] + (p2[0] - p1[0]) * frac
                    lng = p1[1] + (p2[1] - p1[1]) * frac
                    points.append({"lat": round(lat, 6), "lng": round(lng, 6)})
            points.append({"lat": round(to_ll[0], 6), "lng": round(to_ll[1], 6)})
        else:
            steps = max(3, int(haversine(from_ll[0], from_ll[1], to_ll[0], to_ll[1]) / 0.15))
            for i in range(steps + 1):
                frac = i / steps
                lat = from_ll[0] + (to_ll[0] - from_ll[0]) * frac
                lng = from_ll[1] + (to_ll[1] - from_ll[1]) * frac
                points.append({"lat": round(lat, 6), "lng": round(lng, 6)})

        return points

    def render_batch(self, journeys: List[Journey]) -> List[Journey]:
        return [self.render(j) for j in journeys]
