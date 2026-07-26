import uuid
from typing import List, Optional

from backend.routing.models import Journey as RaptorJourney, RoutingRequest
from backend.routing.journey_generator import JourneyGenerator
from backend.routing.journey_validator import JourneyValidator
from backend.routing.journey_ranker import JourneyRanker

from backend.app.journey.models import JourneyResult, JourneySummary
from backend.app.journey.segment_builder import SegmentBuilder
from backend.app.journey.geometry_builder import GeometryBuilder
from backend.app.journey.fare_calculator import FareCalculator
from backend.app.journey.instructions_builder import InstructionsBuilder
from backend.app.journey.timeline_builder import TimelineBuilder


class JourneyBuilder:
    """Orchestrator — produces complete user-ready journeys from RAPTOR results.

    Pipeline:
      1. RAPTOR router → raw journeys
      2. SegmentBuilder → typed, ordered segments
      3. GeometryBuilder → real walking paths + trimmed bus shapes
      4. FareCalculator → segment/journey fares
      5. InstructionsBuilder → human-readable instructions
      6. TimelineBuilder → chronological events
      7. Geometry validation
    """

    def __init__(self, gtfs_index, graphhopper_key: str = ""):
        self.gtfs_index = gtfs_index
        self.generator = JourneyGenerator(gtfs_index)
        self.validator = JourneyValidator()
        self.ranker = JourneyRanker()
        self.segment_builder = SegmentBuilder(gtfs_index.stop, gtfs_index)
        self.geometry_builder = GeometryBuilder(
            shape_index=gtfs_index.shape,
            stop_index=gtfs_index.stop,
            trip_index=gtfs_index.trip,
            graphhopper_key=graphhopper_key,
        )
        self.fare_calculator = FareCalculator()
        self.instructions_builder = InstructionsBuilder()
        self.timeline_builder = TimelineBuilder()

    async def build(self, request: RoutingRequest) -> List[JourneyResult]:
        raptor_journeys = self.generator.generate(request)
        valid = self.validator.validate_batch(raptor_journeys)
        ranked = self.ranker.rank(valid)

        results = []
        for rj in ranked:
            result = await self._build_single(rj, request)
            if result:
                results.append(result)

        return results

    async def _build_single(self, raptor_journey: RaptorJourney, request: RoutingRequest) -> Optional[JourneyResult]:
        segments = self.segment_builder.build(
            raptor_journey,
            source_lat=request.source_lat,
            source_lng=request.source_lng,
            dest_lat=request.dest_lat,
            dest_lng=request.dest_lng,
            source_name=request.source_name,
            dest_name=request.dest_name,
        )
        if not segments:
            return None

        segments = await self._add_geometry(segments)
        segments = self.fare_calculator._annotate_segments(segments)
        segments = self.instructions_builder.build(segments)
        timeline = self.timeline_builder.build(segments)

        walking_time = sum(s.duration_minutes for s in segments
                           if s.segment_type in ("walk", "transfer_walk", "dest_walk"))
        travel_time = sum(s.duration_minutes for s in segments
                          if s.segment_type in ("bus", "metro"))
        waiting_time = max(0.0, raptor_journey.total_duration_minutes - walking_time - travel_time)

        summary = JourneySummary(
            journey_id=str(uuid.uuid4())[:8],
            total_duration_minutes=raptor_journey.total_duration_minutes,
            walking_time_minutes=round(walking_time, 1),
            waiting_time_minutes=round(waiting_time, 1),
            travel_time_minutes=round(travel_time, 1),
            total_fare=self.fare_calculator.calculate_total_fare(segments),
            total_distance_km=raptor_journey.total_distance_km,
            transfers=raptor_journey.transfers,
            confidence=raptor_journey.confidence or 0.5,
            strategy=raptor_journey.strategy,
        )

        scores = raptor_journey.scores.to_dict() if raptor_journey.scores else {}

        return JourneyResult(
            segments=segments,
            timeline=timeline,
            summary=summary,
            raw_scores=scores,
        )

    async def _add_geometry(self, segments):
        walk_segs = [s for s in segments if s.segment_type in ("walk", "transfer_walk", "dest_walk")]
        if walk_segs:
            await self.geometry_builder.build_walking_geometry_batch(walk_segs)
        for seg in segments:
            if seg.segment_type in ("bus", "metro"):
                self.geometry_builder.build_bus_geometry(seg)
        return segments

    def validate_all_geometry(self, results: List[JourneyResult]) -> List[dict]:
        reports = []
        for result in results:
            for seg in result.segments:
                report = self.geometry_builder.validate_segment(seg)
                reports.append(report)
        return reports
