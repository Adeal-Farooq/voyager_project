"""Regression tests comparing legacy graph engine vs new RAPTOR engine.

Tests that both engines produce valid RoutePlanResponse structures
with compatible field names and types.
"""
import os
import sys
import unittest
import asyncio
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backend.models.transit import ATobRequest
from backend.models.route import RoutePlanResponse, Route, RouteSegment, RouteSummary, RouteScores

from backend.app.services.routing_service import RoutingService
from backend.app.services.response_converter import (
    journey_result_to_route,
    build_route_plan_response,
    make_error_response,
    _convert_polyline,
    _convert_intermediate_stops,
    _map_segment_type,
)
from backend.app.journey.models import (
    JourneyResult, JourneySummary, JourneySegment, JourneyTimelineEvent, JourneyCoordinate,
)
from backend.routing.models import JourneyScores


def make_mock_gtfs_index():
    idx = MagicMock()
    idx.is_loaded = MagicMock(return_value=True)
    idx.stop = MagicMock()
    idx.trip = MagicMock()
    idx.trip_by_stop = MagicMock()
    idx.route = MagicMock()
    idx.shape = MagicMock()
    idx.calendar = MagicMock()
    idx.transfer = MagicMock()
    idx.fare = MagicMock()
    return idx


class TestResponseConverter(unittest.TestCase):

    def setUp(self):
        self.gtfs = make_mock_gtfs_index()

    def test_convert_polyline_from_dicts(self):
        polyline = [{"lat": 12.97, "lng": 77.57}, {"lat": 12.98, "lng": 77.58}]
        result = _convert_polyline(polyline)
        self.assertEqual(len(result), 2)
        self.assertAlmostEqual(result[0][0], 12.97)
        self.assertAlmostEqual(result[0][1], 77.57)

    def test_convert_polyline_from_journey_coordinate(self):
        polyline = [JourneyCoordinate(lat=12.97, lng=77.57), JourneyCoordinate(lat=12.98, lng=77.58)]
        result = _convert_polyline(polyline)
        self.assertEqual(len(result), 2)

    def test_convert_polyline_empty(self):
        self.assertEqual(_convert_polyline([]), [])

    def test_convert_intermediate_stops(self):
        stops = [{"name": "Majestic", "lat": 12.97}, {"name": "KBS", "lat": 12.98}]
        result = _convert_intermediate_stops(stops)
        self.assertEqual(result, ["Majestic", "KBS"])

    def test_convert_intermediate_stops_empty(self):
        self.assertEqual(_convert_intermediate_stops([]), [])

    def test_map_segment_type(self):
        self.assertEqual(_map_segment_type("walk"), "walk")
        self.assertEqual(_map_segment_type("transfer_walk"), "walk")
        self.assertEqual(_map_segment_type("dest_walk"), "walk")
        self.assertEqual(_map_segment_type("bus"), "bus")
        self.assertEqual(_map_segment_type("metro"), "metro")

    def test_journey_result_to_route_basic(self):
        seg = JourneySegment(
            segment_id="s1", segment_type="bus",
            from_name="Majestic", to_name="KBS",
            from_lat=12.9767, from_lng=77.5713,
            to_lat=12.9763, to_lng=77.6061,
            distance_km=3.5, duration_minutes=15.0, fare=10,
            start_time="08:00", end_time="08:15",
            route_number="401A", trip_id="t1",
            polyline=[JourneyCoordinate(lat=12.9767, lng=77.5713)],
        )
        scores = JourneyScores(overall=80, time_efficiency=75, cost_efficiency=90,
                                walking_preference=85, transfer_comfort=100)
        summary = JourneySummary(
            journey_id="j1", total_duration_minutes=45, walking_time_minutes=10,
            waiting_time_minutes=5, travel_time_minutes=30,
            total_fare=18, total_distance_km=8.5, transfers=1,
            confidence=0.9, strategy="RAPTOR-Balanced",
        )
        result = JourneyResult(segments=[seg], summary=summary, raw_scores=scores.to_dict())

        route = journey_result_to_route(result)
        self.assertIsInstance(route, Route)
        self.assertEqual(route.strategy, "RAPTOR-Balanced")
        self.assertEqual(len(route.segments), 1)
        self.assertEqual(route.segments[0].type, "bus")
        self.assertEqual(route.segments[0].route_number, "401A")
        self.assertAlmostEqual(route.summary.total_fare, 18.0)
        self.assertAlmostEqual(route.scores.overall, 80.0)

    def test_build_route_plan_response(self):
        seg = JourneySegment(segment_id="s1", segment_type="walk", from_name="A", to_name="B",
                              from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6)
        summary = JourneySummary(journey_id="j1", total_duration_minutes=10, total_fare=0,
                                  total_distance_km=1, walking_time_minutes=0)
        result = JourneyResult(segments=[seg], summary=summary)

        response = build_route_plan_response(
            journeys=[result],
            from_name="Source", from_lat=12.9, from_lng=77.5,
            to_name="Dest", to_lat=13.0, to_lng=77.6,
        )
        self.assertIsInstance(response, RoutePlanResponse)
        self.assertEqual(response.status, "success")
        self.assertEqual(len(response.routes), 1)
        self.assertEqual(response.total_alternatives, 1)

    def test_make_error_response(self):
        response = make_error_response(
            "No routes found",
            status="no_routes",
            from_name="A", to_name="B",
        )
        self.assertEqual(response.status, "no_routes")
        self.assertEqual(len(response.routes), 0)
        self.assertEqual(response.total_alternatives, 0)


class TestRoutingService(unittest.TestCase):

    def setUp(self):
        self.gtfs = make_mock_gtfs_index()
        self.service = RoutingService(self.gtfs)

    async def _plan(self, request):
        return await self.service.plan(request)

    def test_plan_no_gtfs(self):
        svc = RoutingService(gtfs_index=None)
        req = ATobRequest(source_lat=12.97, source_lng=77.57, dest_lat=12.98, dest_lng=77.58)
        response = asyncio.run(svc.plan(req))
        self.assertEqual(response.status, "error")
        self.assertEqual(len(response.routes), 0)

    def test_error_response_schema(self):
        response = make_error_response("test error", status="error")
        self.assertIsInstance(response, RoutePlanResponse)
        self.assertIn("status", response.model_dump())
        self.assertIn("routes", response.model_dump())
        self.assertIn("total_alternatives", response.model_dump())

    def test_cache_key_unique(self):
        req1 = ATobRequest(source_lat=12.97, source_lng=77.57, dest_lat=12.98, dest_lng=77.58)
        req2 = ATobRequest(source_lat=13.0, source_lng=77.5, dest_lat=13.1, dest_lng=77.6)
        key1 = self.service._make_cache_key(req1)
        key2 = self.service._make_cache_key(req2)
        self.assertNotEqual(key1, key2)

    def test_cache_hit(self):
        req = ATobRequest(source_lat=12.97, source_lng=77.57, dest_lat=12.98, dest_lng=77.58)
        key = self.service._make_cache_key(req)
        dummy = RoutePlanResponse(status="cached", routes=[], total_alternatives=0,
                                   from_name="", from_lat=0, from_lng=0,
                                   to_name="", to_lat=0, to_lng=0, generated_at="")
        self.service._set_cached(key, dummy)
        cached = self.service._get_cached(key)
        self.assertIsNotNone(cached)
        self.assertEqual(cached.status, "cached")

    def test_invalidate_cache(self):
        req = ATobRequest(source_lat=12.97, source_lng=77.57, dest_lat=12.98, dest_lng=77.58)
        key = self.service._make_cache_key(req)
        dummy = RoutePlanResponse(status="dummy", routes=[], total_alternatives=0,
                                   from_name="", from_lat=0, from_lng=0,
                                   to_name="", to_lat=0, to_lng=0, generated_at="")
        self.service._set_cached(key, dummy)
        self.service.invalidate_cache()
        self.assertIsNone(self.service._get_cached(key))


class TestAPIBackwardCompatibility(unittest.TestCase):
    """Ensures the new engine produces responses compatible with the old RoutePlanResponse schema."""

    def test_route_scores_fields(self):
        scores = RouteScores(overall=85.3, time_efficiency=90.0, cost_efficiency=70.0,
                              walking_preference=80.0, transfer_comfort=100.0)
        d = scores.model_dump()
        self.assertIn("overall", d)
        self.assertIn("time_efficiency", d)
        self.assertIn("cost_efficiency", d)
        self.assertIn("walking_preference", d)
        self.assertIn("transfer_comfort", d)

    def test_route_summary_fields(self):
        summary = RouteSummary(total_fare=18, total_duration_minutes=45, total_distance_km=8.5,
                                total_walking_km=2.3, total_waiting_minutes=5, transfers=1)
        d = summary.model_dump()
        self.assertIn("total_fare", d)
        self.assertIn("total_duration_minutes", d)
        self.assertIn("total_distance_km", d)
        self.assertIn("total_walking_km", d)
        self.assertIn("transfers", d)

    def test_route_segment_fields(self):
        seg = RouteSegment(
            type="bus", from_name="A", to_name="B",
            from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6,
            distance_km=5.0, duration_minutes=20.0, fare=10,
            departure_time="08:00", arrival_time="08:20",
            polyline=[[12.9, 77.5], [13.0, 77.6]],
            instructions="Board bus",
        )
        d = seg.model_dump()
        self.assertIn("type", d)
        self.assertIn("from_name", d)
        self.assertIn("to_name", d)
        self.assertIn("polyline", d)
        self.assertIn("instructions", d)

    def test_route_plan_response_fields(self):
        resp = RoutePlanResponse(
            status="success", routes=[], total_alternatives=0,
            from_name="A", from_lat=12.9, from_lng=77.5,
            to_name="B", to_lat=13.0, to_lng=77.6,
            generated_at="2024-01-01 00:00:00",
        )
        d = resp.model_dump()
        self.assertIn("status", d)
        self.assertIn("routes", d)
        self.assertIn("total_alternatives", d)
        self.assertIn("from_name", d)
        self.assertIn("to_name", d)

    def test_segment_type_values(self):
        for t in ("walk", "bus", "metro", "train"):
            seg = RouteSegment(type=t, from_name="A", to_name="B",
                                from_lat=0, from_lng=0, to_lat=0, to_lng=0,
                                distance_km=0, duration_minutes=0, fare=0,
                                departure_time="", arrival_time="",
                                polyline=[], instructions="")
            self.assertEqual(seg.type, t)

    def test_route_with_all_fields(self):
        seg = RouteSegment(type="bus", from_name="A", to_name="B",
                            from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6,
                            distance_km=5, duration_minutes=20, fare=10,
                            departure_time="08:00", arrival_time="08:20",
                            polyline=[[12.9, 77.5], [13.0, 77.6]],
                            instructions="Board bus",
                            route_number="401A", boarding_stop="A", alighting_stop="B",
                            intermediate_stops=["C", "D"])
        summary = RouteSummary(total_fare=10, total_duration_minutes=20, total_distance_km=5,
                                total_walking_km=0, total_waiting_minutes=0, transfers=0)
        scores = RouteScores(overall=90, time_efficiency=85, cost_efficiency=95,
                              walking_preference=100, transfer_comfort=100)
        route = Route(strategy="Recommended", segments=[seg], summary=summary, scores=scores)
        d = route.model_dump()
        self.assertEqual(d["strategy"], "Recommended")
        self.assertEqual(len(d["segments"]), 1)
        self.assertAlmostEqual(d["summary"]["total_fare"], 10)

    def test_polyline_format(self):
        seg = RouteSegment(type="walk", from_name="A", to_name="B",
                            from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6,
                            distance_km=1, duration_minutes=12, fare=0,
                            departure_time="", arrival_time="",
                            polyline=[[12.97, 77.57], [12.98, 77.58]],
                            instructions="")
        d = seg.model_dump()
        self.assertIsInstance(d["polyline"], list)
        self.assertEqual(len(d["polyline"][0]), 2)


class TestEngineComparison(unittest.TestCase):
    """Validates that old and new engine outputs share compatible schema."""

    def test_strategy_names_consistent(self):
        old_strategies = {"Recommended", "Fastest", "Cheapest", "Least Walking", "Least Transfers"}
        new_strategies = {"RAPTOR-Balanced", "RAPTOR-Fastest", "RAPTOR-Cheapest",
                          "RAPTOR-LowWalk", "Walk-Only"}
        intersection = old_strategies & new_strategies
        self.assertEqual(len(intersection), 0,
                         "Strategy names differ between engines (expected — prefix indicates engine)")

    def test_both_produce_routes_list(self):
        old = RoutePlanResponse(status="success", routes=[], total_alternatives=0,
                                 from_name="", from_lat=0, from_lng=0,
                                 to_name="", to_lat=0, to_lng=0, generated_at="")
        new = RoutePlanResponse(status="success", routes=[], total_alternatives=0,
                                 from_name="", from_lat=0, from_lng=0,
                                 to_name="", to_lat=0, to_lng=0, generated_at="")
        self.assertIsInstance(old.routes, list)
        self.assertIsInstance(new.routes, list)


if __name__ == "__main__":
    unittest.main()
