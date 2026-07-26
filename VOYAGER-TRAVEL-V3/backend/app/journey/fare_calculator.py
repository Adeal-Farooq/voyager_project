from typing import List
from backend.app.journey.models import JourneySegment


class FareCalculator:
    """Calculates fares for journey segments and total journey.

    Bus fare: distance-based slabs
    Walk: free
    Transfer: no additional cost (included in bus fare)
    """

    FARE_SLABS = [
        (2, 6), (3, 8), (4, 10), (5, 12), (6, 14),
        (7, 16), (8, 18), (9, 20), (10, 22), (999, 24),
    ]

    def calculate_segment_fare(self, segment: JourneySegment) -> float:
        if segment.segment_type in ("walk", "transfer_walk", "dest_walk"):
            return 0.0
        if segment.segment_type == "metro":
            return self._metro_fare(segment.distance_km)
        return self._bus_fare(segment.distance_km)

    def calculate_total_fare(self, segments: List[JourneySegment]) -> float:
        return sum(self.calculate_segment_fare(s) for s in segments)

    def _annotate_segments(self, segments: List[JourneySegment]) -> List[JourneySegment]:
        for seg in segments:
            seg.fare = self.calculate_segment_fare(seg)
        return segments

    def _bus_fare(self, distance_km: float) -> float:
        for max_km, fare in self.FARE_SLABS:
            if distance_km <= max_km:
                return float(fare)
        return 24.0

    def _metro_fare(self, distance_km: float) -> float:
        slabs = [(2, 10), (5, 15), (10, 25), (15, 35), (20, 45), (999, 55)]
        for max_km, fare in slabs:
            if distance_km <= max_km:
                return float(fare)
        return 55.0
