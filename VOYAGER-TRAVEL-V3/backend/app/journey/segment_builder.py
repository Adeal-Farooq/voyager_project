import uuid
from typing import List, Optional

from backend.routing.models import Journey as RaptorJourney, RoutingSegment as RaptorSegment
from backend.app.journey.models import JourneySegment
from backend.app.journey.utils import haversine


class SegmentBuilder:
    """Converts RAPTOR raw journey output into typed, ordered journey segments.

    Segment types produced:
      - walk: walking from source to first bus stop
      - bus: GTFS bus transit
      - transfer_walk: walking between bus stops during a transfer
      - dest_walk: walking from last alight stop to destination
      - metro: metro transit (Phase 4+)
    """

    def __init__(self, stop_index=None, gtfs_index=None):
        self.stop_index = stop_index
        self.gtfs_index = gtfs_index

    def build(self, raptor_journey: RaptorJourney, source_lat: float, source_lng: float,
              dest_lat: float, dest_lng: float, source_name: str = "Source",
              dest_name: str = "Destination") -> List[JourneySegment]:
        raw = raptor_journey.segments
        if not raw:
            return []

        segments = []
        seen_walk_from_source = False

        for i, seg in enumerate(raw):
            seg_type = self._resolve_segment_type(seg, raw, i)
            seg_id = str(uuid.uuid4())[:8]

            distance = seg.distance_km if seg.distance_km > 0 else haversine(
                seg.from_lat, seg.from_lng, seg.to_lat, seg.to_lng
            )

            if seg_type == "walk" and i == 0:
                seg_type = "walk"
                if not seen_walk_from_source:
                    seen_walk_from_source = True
            elif seg_type == "walk" and i > 0:
                prev = raw[i - 1]
                next_raw = raw[i + 1] if i + 1 < len(raw) else None
                if prev.type in ("bus", "metro") and next_raw and next_raw.type in ("bus", "metro"):
                    seg_type = "transfer_walk"
                elif i == len(raw) - 1:
                    seg_type = "dest_walk"
                else:
                    seg_type = "walk"

            if seg_type == "dest_walk":
                from_name = seg.from_name or prev_to_name
                to_name = dest_name
                from_lat = seg.from_lat
                from_lng = seg.from_lng
                to_lat = dest_lat
                to_lng = dest_lng
                distance = haversine(from_lat, from_lng, to_lat, to_lng)
            else:
                from_name = seg.from_name
                to_name = seg.to_name
                from_lat = seg.from_lat
                from_lng = seg.from_lng
                to_lat = seg.to_lat
                to_lng = seg.to_lng

            if seg_type == "walk" and i == 0:
                from_name = source_name
                from_lat = source_lat
                from_lng = source_lng
                to_name = seg.to_name or seg.from_name
                to_lat = seg.to_lat
                to_lng = seg.to_lng
                distance = haversine(from_lat, from_lng, to_lat, to_lng)

            transit_type = "bus"
            if seg.route_number and ("METRO" in seg.route_number.upper() or "PURPLE" in seg.route_number.upper()
                                     or "GREEN" in seg.route_number.upper()):
                transit_type = "metro"

            route_number = seg.route_number
            trip_id = seg.trip_id
            shape_id = self._resolve_shape_id(trip_id) if trip_id else None

            duration = seg.duration_minutes if seg.duration_minutes > 0 else (distance / 18 * 60 if seg_type in ("bus", "metro") else (distance / 5 * 60))

            segment = JourneySegment(
                segment_id=seg_id,
                segment_type=seg_type if seg_type != "walk" else seg_type,
                from_name=from_name,
                to_name=to_name,
                from_lat=from_lat,
                from_lng=from_lng,
                to_lat=to_lat,
                to_lng=to_lng,
                start_time=seg.departure_time,
                end_time=seg.arrival_time,
                duration_minutes=duration,
                distance_km=distance,
                fare=seg.fare,
                route_number=route_number,
                trip_id=trip_id,
                shape_id=shape_id,
                instructions=seg.instructions,
                polyline=[{"lat": p["lat"], "lng": p["lng"]} for p in seg.polyline] if seg.polyline else [],
                intermediate_stops=seg.intermediate_stops,
                waiting_minutes=seg.waiting_minutes,
                stop_count=len(seg.intermediate_stops) + 1 if seg.intermediate_stops else 0,
            )
            segments.append(segment)
            prev_to_name = seg.to_name or dest_name

        return segments

    def _resolve_segment_type(self, seg: RaptorSegment, all_segments: List[RaptorSegment], idx: int) -> str:
        if seg.type in ("bus", "metro"):
            return "bus"
        return "walk"

    def _resolve_shape_id(self, trip_id: str) -> Optional[str]:
        if not self.gtfs_index or not self.gtfs_index.trip:
            return None
        try:
            return self.gtfs_index.trip.get_shape_id(trip_id)
        except Exception:
            return None
