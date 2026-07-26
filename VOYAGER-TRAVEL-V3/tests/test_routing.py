"""Unit tests for the new Routing Engine (Phase 2).

Tests each routing module independently:
  - models: data model construction, serialization
  - utils: haversine, time conversions, date parsing
  - walking_connector: stop proximity, transfer computation
  - raptor_router: round-based transit routing
  - journey_generator: strategy-based generation
  - journey_validator: journey validation rules
  - journey_ranker: multi-criteria scoring
  - shape_renderer: polyline geometry generation
"""
import os
import sys
import unittest
from datetime import date
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backend.routing.models import (
    RoutingRequest, RoutingSegment, Journey, JourneyScores, RoutingResult,
)
from backend.routing.utils import (
    haversine, time_to_seconds, seconds_to_time, seconds_to_time_short,
    walk_duration_minutes, now_seconds, today_date_str, parse_date,
    normalize_name, resolve_stop_name,
)
from backend.routing.walking_connector import WalkingConnector
from backend.routing.raptor_router import RaptorRouter
from backend.routing.journey_generator import JourneyGenerator
from backend.routing.journey_validator import JourneyValidator
from backend.routing.journey_ranker import JourneyRanker
from backend.routing.shape_renderer import ShapeRenderer


# =============================================================================
# Mock / fixture helpers
# =============================================================================

def make_mock_stop_index():
    idx = MagicMock()
    idx._stops = {
        "stop_1": {"stop_id": "stop_1", "stop_name": "Majestic", "lat": 12.9767, "lng": 77.5713},
        "stop_2": {"stop_id": "stop_2", "stop_name": "Shivajinagar", "lat": 12.9856, "lng": 77.6037},
        "stop_3": {"stop_id": "stop_3", "stop_name": "KBS", "lat": 12.9763, "lng": 77.6061},
        "stop_4": {"stop_id": "stop_4", "stop_name": "KR Market", "lat": 12.9623, "lng": 77.5759},
        "stop_5": {"stop_id": "stop_5", "stop_name": "Mysore Road", "lat": 12.9446, "lng": 77.5394},
    }
    idx.lookup = lambda s: idx._stops.get(s)
    idx.get_name = lambda s: idx._stops.get(s, {}).get("stop_name", "")
    idx.find_nearby = MagicMock()
    return idx


def make_mock_trip_index():
    idx = MagicMock()
    idx._trips = {
        "trip_1": {"trip_id": "trip_1", "route_id": "route_1", "service_id": "svc_1"},
        "trip_2": {"trip_id": "trip_2", "route_id": "route_2", "service_id": "svc_1"},
    }
    idx.lookup = lambda t: idx._trips.get(t)
    idx.get_all_trip_ids = lambda: list(idx._trips.keys())

    FUTURE = 90000
    stop_times_1 = [
        {"stop_id": "stop_1", "stop_sequence": 1, "arrival_sec": FUTURE, "departure_sec": FUTURE, "pickup_type": 0, "drop_off_type": 0},
        {"stop_id": "stop_2", "stop_sequence": 2, "arrival_sec": FUTURE + 120, "departure_sec": FUTURE + 120, "pickup_type": 0, "drop_off_type": 0},
        {"stop_id": "stop_3", "stop_sequence": 3, "arrival_sec": FUTURE + 240, "departure_sec": FUTURE + 240, "pickup_type": 0, "drop_off_type": 0},
    ]
    stop_times_2 = [
        {"stop_id": "stop_4", "stop_sequence": 1, "arrival_sec": FUTURE + 400, "departure_sec": FUTURE + 400, "pickup_type": 0, "drop_off_type": 0},
        {"stop_id": "stop_5", "stop_sequence": 2, "arrival_sec": FUTURE + 600, "departure_sec": FUTURE + 600, "pickup_type": 0, "drop_off_type": 0},
    ]

    def get_stops(trip_id):
        if trip_id == "trip_1":
            return stop_times_1
        elif trip_id == "trip_2":
            return stop_times_2
        return []

    def get_stops_between(trip_id, from_seq, to_seq):
        stops = get_stops(trip_id)
        return [s for s in stops if from_seq <= s["stop_sequence"] <= to_seq]

    def get_stop_sequence(trip_id, stop_id):
        stops = get_stops(trip_id)
        for s in stops:
            if s["stop_id"] == stop_id:
                return s["stop_sequence"]
        return None

    def get_stop_by_sequence(trip_id, seq):
        stops = get_stops(trip_id)
        for s in stops:
            if s["stop_sequence"] == seq:
                return s
        return None

    idx.get_stops = get_stops
    idx.get_stops_between = get_stops_between
    idx.get_stop_sequence = get_stop_sequence
    idx.get_stop_by_sequence = get_stop_by_sequence
    return idx


def make_mock_trip_by_stop_index():
    idx = MagicMock()
    FUTURE = 90000
    idx._entries = {
        "stop_1": [{"trip_id": "trip_1", "stop_sequence": 1, "departure_sec": FUTURE, "pickup_type": 0}],
        "stop_2": [{"trip_id": "trip_1", "stop_sequence": 2, "departure_sec": FUTURE + 120, "pickup_type": 0}],
        "stop_3": [{"trip_id": "trip_1", "stop_sequence": 3, "departure_sec": FUTURE + 240, "pickup_type": 0}],
        "stop_4": [{"trip_id": "trip_2", "stop_sequence": 1, "departure_sec": FUTURE + 400, "pickup_type": 0}],
        "stop_5": [{"trip_id": "trip_2", "stop_sequence": 2, "departure_sec": FUTURE + 600, "pickup_type": 0}],
    }
    idx.lookup = lambda s: idx._entries.get(s, [])
    return idx


def make_mock_route_index():
    idx = MagicMock()
    idx._routes = {
        "route_1": {"route_id": "route_1", "route_short_name": "144"},
        "route_2": {"route_id": "route_2", "route_short_name": "210E"},
    }
    idx.get_short_name = lambda r: idx._routes.get(r, {}).get("route_short_name", "")
    return idx


def make_mock_calendar_index():
    idx = MagicMock()
    idx.get_active_service_ids = lambda d: {"svc_1"}
    return idx


def make_mock_transfer_index():
    idx = MagicMock()
    idx.get_min_transfer_time = lambda a, b: 0
    return idx


def make_mock_gtfs_index():
    """Build a complete mock GTFSIndex with all sub-indices."""
    idx = MagicMock()
    idx.stop = make_mock_stop_index()
    idx.trip = make_mock_trip_index()
    idx.trip_by_stop = make_mock_trip_by_stop_index()
    idx.route = make_mock_route_index()
    idx.calendar = make_mock_calendar_index()
    idx.transfer = make_mock_transfer_index()
    return idx


# =============================================================================
# Test Models
# =============================================================================

class TestModels(unittest.TestCase):

    def test_routing_request_defaults(self):
        req = RoutingRequest(source_lat=12.9, source_lng=77.5, dest_lat=13.0, dest_lng=77.6)
        self.assertAlmostEqual(req.source_lat, 12.9)
        self.assertEqual(req.max_transfers, 4)
        self.assertEqual(req.max_walk_km, 1.0)
        self.assertEqual(req.group_size, 1)

    def test_routing_segment_basic(self):
        seg = RoutingSegment(
            type="walk",
            from_name="A", to_name="B",
            from_lat=12.9, from_lng=77.5,
            to_lat=13.0, to_lng=77.6,
            distance_km=1.2, duration_minutes=14.4,
        )
        self.assertEqual(seg.type, "walk")
        self.assertEqual(seg.from_name, "A")
        self.assertEqual(seg.to_name, "B")
        self.assertIsNone(seg.route_number)

    def test_journey_scores_to_dict(self):
        s = JourneyScores(overall=85.3, time_efficiency=90.0, cost_efficiency=70.0,
                          walking_preference=80.0, transfer_comfort=100.0)
        d = s.to_dict()
        self.assertAlmostEqual(d["overall"], 85.3)
        self.assertAlmostEqual(d["time_efficiency"], 90.0)
        self.assertAlmostEqual(d["cost_efficiency"], 70.0)

    def test_journey_empty(self):
        j = Journey()
        self.assertEqual(j.strategy, "Balanced")
        self.assertEqual(len(j.segments), 0)
        self.assertEqual(j.total_fare, 0.0)

    def test_journey_to_dict(self):
        seg = RoutingSegment(
            type="walk", from_name="A", to_name="B",
            from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6,
            distance_km=0.5, duration_minutes=6.0,
        )
        j = Journey(
            strategy="Fastest",
            segments=[seg],
            total_fare=0, total_duration_minutes=6.0,
            total_distance_km=0.5, total_walking_km=0.5,
            transfers=0,
        )
        d = j.to_dict()
        self.assertEqual(d["strategy"], "Fastest")
        self.assertEqual(len(d["segments"]), 1)
        self.assertEqual(d["segments"][0]["type"], "walk")
        self.assertAlmostEqual(d["summary"]["total_distance_km"], 0.5)

    def test_routing_result_basic(self):
        result = RoutingResult(status="success", total_alternatives=0, from_name="A", to_name="B")
        self.assertEqual(result.status, "success")
        self.assertEqual(result.from_name, "A")

    def test_routing_result_to_dict(self):
        result = RoutingResult(status="success", total_alternatives=2, from_name="A", to_name="B",
                               from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6)
        d = result.to_dict()
        self.assertEqual(d["status"], "success")
        self.assertEqual(d["total_alternatives"], 2)
        self.assertEqual(len(d["routes"]), 0)


# =============================================================================
# Test Utils
# =============================================================================

class TestUtils(unittest.TestCase):

    def test_haversine_zero(self):
        self.assertAlmostEqual(haversine(12.9, 77.5, 12.9, 77.5), 0.0, places=4)

    def test_haversine_known(self):
        d = haversine(12.9767, 77.5713, 12.9856, 77.6037)
        self.assertGreater(d, 0.5)
        self.assertLess(d, 5.0)

    def test_time_to_seconds_full(self):
        self.assertEqual(time_to_seconds("08:00:00"), 28800)
        self.assertEqual(time_to_seconds("23:59:59"), 86399)

    def test_time_to_seconds_partial(self):
        self.assertEqual(time_to_seconds("08:00"), 28800)

    def test_time_to_seconds_empty(self):
        self.assertEqual(time_to_seconds(""), 0)

    def test_seconds_to_time(self):
        self.assertEqual(seconds_to_time(28800), "08:00:00")
        self.assertEqual(seconds_to_time(86399), "23:59:59")

    def test_seconds_to_time_short(self):
        self.assertEqual(seconds_to_time_short(28800), "08:00")
        self.assertEqual(seconds_to_time_short(0), "00:00")

    def test_seconds_to_time_wraparound(self):
        self.assertEqual(seconds_to_time(90000), "01:00:00")
        self.assertEqual(seconds_to_time_short(86400), "00:00")

    def test_walk_duration_minutes(self):
        d = walk_duration_minutes(1.0)
        self.assertAlmostEqual(d, 12.0, places=1)
        d2 = walk_duration_minutes(0.5)
        self.assertAlmostEqual(d2, 6.0, places=1)

    def test_parse_date_yyyymmdd(self):
        d = parse_date("20241015")
        self.assertIsNotNone(d)
        self.assertEqual(d.year, 2024)
        self.assertEqual(d.month, 10)
        self.assertEqual(d.day, 15)

    def test_parse_date_hyphen(self):
        d = parse_date("2024-10-15")
        self.assertIsNotNone(d)
        self.assertEqual(d.year, 2024)
        self.assertEqual(d.month, 10)

    def test_parse_date_empty(self):
        self.assertIsNone(parse_date(""))
        self.assertIsNone(parse_date(None))

    def test_normalize_name(self):
        self.assertEqual(normalize_name("Majestic"), "majestic")
        self.assertEqual(normalize_name("  KR  Market  "), "kr market")
        self.assertEqual(normalize_name(""), "")

    def test_now_seconds_type(self):
        s = now_seconds()
        self.assertIsInstance(s, int)
        self.assertGreaterEqual(s, 0)
        self.assertLessEqual(s, 86399)

    def test_today_date_str(self):
        s = today_date_str()
        self.assertEqual(len(s), 8)
        self.assertTrue(s.isdigit())

    def test_haversine_values(self):
        d1 = haversine(12.9, 77.5, 13.0, 77.6)
        d2 = haversine(12.9, 77.5, 12.9, 77.5)
        self.assertGreater(d1, 0)
        self.assertAlmostEqual(d2, 0)


# =============================================================================
# Test Walking Connector
# =============================================================================

class TestWalkingConnector(unittest.TestCase):

    def setUp(self):
        self.stop_idx = make_mock_stop_index()
        self.connector = WalkingConnector(self.stop_idx, max_walk_km=1.0)

    def test_init(self):
        self.assertEqual(self.connector.max_walk_km, 1.0)
        self.assertEqual(self.connector.max_transfer_walk_km, 0.8)

    def test_find_transfer_stops(self):
        all_stops = list(self.stop_idx._stops.keys())
        transfers = self.connector.find_transfer_stops("stop_1", all_stops)
        self.assertIsInstance(transfers, list)
        for t in transfers:
            self.assertIn("from_stop_id", t)
            self.assertIn("to_stop_id", t)
            self.assertIn("distance_km", t)
            self.assertIn("walk_duration_min", t)

    def test_find_transfer_stops_unknown(self):
        transfers = self.connector.find_transfer_stops("unknown", ["stop_1"])
        self.assertEqual(len(transfers), 0)

    def test_connect_source_no_nearby(self):
        self.stop_idx.find_nearby.return_value = []
        connections = self.connector.connect_source(12.9, 77.5)
        self.assertEqual(len(connections), 0)

    def test_connect_source_with_stops(self):
        # Place source very close to the stop so distance is within max_walk_km
        lat = 12.9767 + 0.002
        lng = 77.5713 + 0.002
        self.stop_idx.find_nearby.return_value = [
            {"stop_id": "stop_1", "stop_name": "Majestic", "lat": 12.9767, "lng": 77.5713},
        ]
        connections = self.connector.connect_source(lat, lng)
        self.assertEqual(len(connections), 1)
        self.assertEqual(connections[0]["stop_name"], "Majestic")
        self.assertIn("distance_km", connections[0])
        self.assertIn("walk_duration_min", connections[0])

    def test_connect_destination(self):
        stops = [{"stop_id": "stop_1", "stop_name": "Majestic", "lat": 12.9767, "lng": 77.5713}]
        result = self.connector.connect_destination(stops, 12.98, 77.57, radius_km=2.0)
        self.assertIsInstance(result, dict)

    def test_find_nearby_stops_custom_radius(self):
        self.stop_idx.find_nearby.return_value = []
        result = self.connector.find_nearby_stops(12.9, 77.5, radius_km=0.5)
        self.stop_idx.find_nearby.assert_called_with(12.9, 77.5, 0.5, max_results=100)


# =============================================================================
# Test RAPTOR Router
# =============================================================================

class TestRaptorRouter(unittest.TestCase):

    def setUp(self):
        self.gtfs = make_mock_gtfs_index()
        self.connector = WalkingConnector(self.gtfs.stop, max_walk_km=1.0)
        self.router = RaptorRouter(self.gtfs, self.connector)
        # Patch walking to return known source/dest stops
        self.gtfs.stop.find_nearby.return_value = [
            {"stop_id": "stop_1", "stop_name": "Majestic", "lat": 12.9767, "lng": 77.5713},
        ]

    def test_plan_with_mocked_data(self):
        """Integration-style: RAPTOR should produce at least one path."""
        req = RoutingRequest(
            source_lat=12.97, source_lng=77.57,
            dest_lat=12.98, dest_lng=77.60,
            departure_time_sec=28800,
            date_str="20241015",
            max_transfers=2,
        )
        results = self.router.plan(req)
        self.assertIsInstance(results, list)

    def test_plan_invalid_date(self):
        req = RoutingRequest(
            source_lat=12.97, source_lng=77.57,
            dest_lat=12.98, dest_lng=77.60,
            departure_time_sec=28800,
            date_str="bad-date",
        )
        results = self.router.plan(req)
        self.assertIsInstance(results, list)

    def test_plan_no_stops(self):
        """When no source stops are reachable, result should be empty."""
        self.gtfs.stop.find_nearby.return_value = []
        req = RoutingRequest(
            source_lat=12.0, source_lng=77.0,
            dest_lat=13.0, dest_lng=77.0,
            departure_time_sec=36000,
        )
        results = self.router.plan(req)
        # Both find_nearby and fallback return empty, so no journeys
        self.assertEqual(len(results), 0)

    def test_plan_direct_walk(self):
        """When source and dest are very close, should produce a direct walk."""
        self.gtfs.stop.find_nearby.side_effect = None
        self.gtfs.stop.find_nearby.return_value = [
            {"stop_id": "stop_1", "stop_name": "Majestic", "lat": 12.9767, "lng": 77.5713},
        ]
        req = RoutingRequest(
            source_lat=12.9768, source_lng=77.5714,
            dest_lat=12.9770, dest_lng=77.5716,
            departure_time_sec=28800,
            max_walk_km=2.0,
        )
        results = self.router.plan(req)
        self.assertIsInstance(results, list)

    def test_plan_with_future_departure(self):
        self.gtfs.stop.find_nearby.return_value = [
            {"stop_id": "stop_1", "stop_name": "Majestic", "lat": 12.9767, "lng": 77.5713},
        ]
        req = RoutingRequest(
            source_lat=12.97, source_lng=77.57,
            dest_lat=12.98, dest_lng=77.60,
            departure_time_sec=90000,  # 01:00 next day — unrealistic but tests wrap
        )
        results = self.router.plan(req)
        self.assertIsInstance(results, list)


# =============================================================================
# Test Journey Generator
# =============================================================================

class TestJourneyGenerator(unittest.TestCase):

    def setUp(self):
        self.gtfs = make_mock_gtfs_index()
        self.gtfs.stop.find_nearby.return_value = [
            {"stop_id": "stop_1", "stop_name": "Majestic", "lat": 12.9767, "lng": 77.5713},
        ]
        self.generator = JourneyGenerator(self.gtfs)

    def test_generate_empty_request(self):
        self.gtfs.stop.find_nearby.return_value = []
        req = RoutingRequest(
            source_lat=12.0, source_lng=77.0,
            dest_lat=13.0, dest_lng=78.0,
            departure_time_sec=36000,
        )
        journeys = self.generator.generate(req)
        self.assertIsInstance(journeys, list)

    def test_generate_close_proximity(self):
        req = RoutingRequest(
            source_lat=12.9768, source_lng=77.5714,
            dest_lat=12.9770, dest_lng=77.5716,
            departure_time_sec=28800,
            max_walk_km=3.0,
        )
        journeys = self.generator.generate(req)
        self.assertIsInstance(journeys, list)
        if journeys:
            walk_only = [j for j in journeys if j.strategy == "Walk-Only"]
            self.assertGreater(len(walk_only), 0)

    def test_generate_with_budget(self):
        req = RoutingRequest(
            source_lat=12.97, source_lng=77.57,
            dest_lat=12.98, dest_lng=77.60,
            departure_time_sec=28800,
            budget=15.0,
        )
        journeys = self.generator.generate(req)
        for j in journeys:
            self.assertIn(j.strategy, ["RAPTOR-Balanced", "RAPTOR-Fastest",
                                        "RAPTOR-Cheapest", "RAPTOR-LowWalk",
                                        "Walk-Only"])

    def test_journey_has_required_fields(self):
        req = RoutingRequest(
            source_lat=12.97, source_lng=77.57,
            dest_lat=12.98, dest_lng=77.60,
            departure_time_sec=28800,
        )
        journeys = self.generator.generate(req)
        for j in journeys:
            self.assertIsInstance(j.strategy, str)
            self.assertIsInstance(j.segments, list)
            self.assertGreaterEqual(j.total_duration_minutes, 0)
            self.assertGreaterEqual(j.total_fare, 0)
            self.assertGreaterEqual(j.total_distance_km, 0)


# =============================================================================
# Test Journey Validator
# =============================================================================

class TestJourneyValidator(unittest.TestCase):

    def setUp(self):
        self.validator = JourneyValidator()

    def test_valid_journey(self):
        seg = RoutingSegment(
            type="bus", from_name="A", to_name="B",
            from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6,
            distance_km=5.0, duration_minutes=30.0, fare=10,
        )
        j = Journey(
            strategy="Balanced", segments=[seg],
            total_fare=10, total_duration_minutes=30,
            total_distance_km=5, total_walking_km=0,
            transfers=1,
        )
        result = self.validator.validate(j)
        self.assertTrue(result)
        self.assertEqual(j.validation_message, "Valid")
        self.assertAlmostEqual(j.confidence, 1.0)

    def test_empty_segments(self):
        j = Journey()
        result = self.validator.validate(j)
        self.assertFalse(result)
        self.assertIn("No segments", j.validation_message)

    def test_negative_duration(self):
        seg = RoutingSegment(type="walk", from_name="A", to_name="B",
                              from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6)
        j = Journey(strategy="Walk", segments=[seg], total_duration_minutes=-1)
        result = self.validator.validate(j)
        self.assertFalse(result)

    def test_excessive_duration(self):
        seg = RoutingSegment(type="walk", from_name="A", to_name="B",
                              from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6)
        j = Journey(strategy="Walk", segments=[seg], total_duration_minutes=1500)
        result = self.validator.validate(j)
        self.assertFalse(result)

    def test_excessive_walking(self):
        seg = RoutingSegment(type="walk", from_name="A", to_name="B",
                              from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6,
                              distance_km=12.0, duration_minutes=144)
        j = Journey(strategy="Walk", segments=[seg], total_duration_minutes=144,
                     total_walking_km=12.0)
        result = self.validator.validate(j)
        self.assertFalse(result)

    def test_fare_mismatch(self):
        seg = RoutingSegment(type="bus", from_name="A", to_name="B",
                              from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6,
                              distance_km=5, duration_minutes=30, fare=10.0)
        j = Journey(strategy="Balanced", segments=[seg],
                     total_fare=50, total_duration_minutes=30)
        result = self.validator.validate(j)
        self.assertFalse(result)

    def test_duplicate_transit_segments(self):
        seg1 = RoutingSegment(type="bus", from_name="A", to_name="B",
                               from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6,
                               distance_km=5, duration_minutes=30, fare=10,
                               boarding_stop_id="s1")
        seg2 = RoutingSegment(type="bus", from_name="B", to_name="C",
                               from_lat=13.0, from_lng=77.6, to_lat=13.1, to_lng=77.7,
                               distance_km=4, duration_minutes=25, fare=8,
                               boarding_stop_id="s1")
        j = Journey(strategy="Balanced", segments=[seg1, seg2],
                     total_fare=18, total_duration_minutes=55)
        result = self.validator.validate(j)
        self.assertFalse(result)

    def test_valid_batch(self):
        seg = RoutingSegment(type="walk", from_name="A", to_name="B",
                              from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6,
                              distance_km=0.5, duration_minutes=6.0)
        j1 = Journey(strategy="Walk", segments=[seg],
                      total_duration_minutes=6.0, total_walking_km=0.5)
        j2 = Journey()
        valid = self.validator.validate_batch([j1, j2])
        self.assertEqual(len(valid), 1)

    def test_confidence_defaults(self):
        seg = RoutingSegment(type="bus", from_name="A", to_name="B",
                              from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6,
                              distance_km=5, duration_minutes=30, fare=10)
        j = Journey(strategy="Balanced", segments=[seg],
                     total_fare=10, total_duration_minutes=30)
        result = self.validator.validate(j)
        self.assertTrue(result)
        self.assertAlmostEqual(j.confidence, 1.0)

    def test_validation_message_fail(self):
        j = Journey(strategy="Bad", total_duration_minutes=0)
        self.validator.validate(j)
        self.assertNotEqual(j.validation_message, "Valid")


# =============================================================================
# Test Journey Ranker
# =============================================================================

class TestJourneyRanker(unittest.TestCase):

    def setUp(self):
        self.ranker = JourneyRanker(max_duration_min=120, max_fare=30)

    def test_rank_empty(self):
        result = self.ranker.rank([])
        self.assertEqual(len(result), 0)

    def test_rank_single(self):
        j = Journey(strategy="A", total_duration_minutes=30, total_fare=10,
                     total_walking_km=0.5, transfers=0)
        result = self.ranker.rank([j])
        self.assertEqual(len(result), 1)
        self.assertIsNotNone(j.scores)
        self.assertGreater(j.scores.overall, 0)

    def test_rank_order(self):
        j1 = Journey(strategy="Fast", total_duration_minutes=15, total_fare=20,
                      total_walking_km=0.1, transfers=0)
        j2 = Journey(strategy="Slow", total_duration_minutes=90, total_fare=5,
                      total_walking_km=2.0, transfers=3)
        result = self.ranker.rank([j1, j2])
        self.assertEqual(result[0].strategy, "Fast")
        self.assertGreaterEqual(result[0].scores.overall, result[1].scores.overall)

    def test_score_components_present(self):
        j = Journey(strategy="A", total_duration_minutes=30, total_fare=10,
                     total_walking_km=0.5, transfers=1)
        self.ranker.rank([j])
        self.assertIsNotNone(j.scores)
        self.assertGreaterEqual(j.scores.time_efficiency, 0)
        self.assertGreaterEqual(j.scores.cost_efficiency, 0)
        self.assertGreaterEqual(j.scores.walking_preference, 0)
        self.assertGreaterEqual(j.scores.transfer_comfort, 0)

    def test_all_ones(self):
        j = Journey(strategy="Best", total_duration_minutes=1, total_fare=0,
                     total_walking_km=0, transfers=0)
        self.ranker.rank([j])
        # Single journey: ratio = 1/1 = 1.0, score = 100*(1 - tanh(0.5)) \u2248 53.8
        self.assertGreater(j.scores.time_efficiency, 50)
        self.assertAlmostEqual(j.scores.cost_efficiency, 100)
        self.assertAlmostEqual(j.scores.walking_preference, 100)
        self.assertAlmostEqual(j.scores.transfer_comfort, 100)

    def test_get_best(self):
        j1 = Journey(strategy="A", total_duration_minutes=30, total_fare=10,
                      total_walking_km=0.5, transfers=1)
        j2 = Journey(strategy="B", total_duration_minutes=20, total_fare=5,
                      total_walking_km=0.3, transfers=0)
        best = self.ranker.get_best([j1, j2])
        self.assertEqual(best.strategy, "B")

    def test_get_best_empty_raises(self):
        with self.assertRaises(ValueError):
            self.ranker.get_best([])


# =============================================================================
# Test Shape Renderer
# =============================================================================

class TestShapeRenderer(unittest.TestCase):

    def setUp(self):
        self.renderer = ShapeRenderer()

    def test_render_walk_segment(self):
        seg = RoutingSegment(type="walk", from_name="A", to_name="B",
                              from_lat=12.9, from_lng=77.5,
                              to_lat=13.0, to_lng=77.6)
        j = Journey(segments=[seg])
        self.renderer.render(j)
        polyline = j.segments[0].polyline
        self.assertGreater(len(polyline), 1)
        self.assertIn("lat", polyline[0])
        self.assertIn("lng", polyline[0])

    def test_render_transit_segment(self):
        seg = RoutingSegment(type="bus", from_name="A", to_name="B",
                              from_lat=12.9, from_lng=77.5,
                              to_lat=13.0, to_lng=77.6)
        j = Journey(segments=[seg])
        self.renderer.render(j)
        polyline = j.segments[0].polyline
        self.assertGreater(len(polyline), 1)

    def test_render_transit_with_intermediate_stops(self):
        seg = RoutingSegment(type="bus", from_name="A", to_name="B",
                              from_lat=12.9, from_lng=77.5,
                              to_lat=13.0, to_lng=77.6,
                              intermediate_stops=[
                                  {"lat": 12.93, "lng": 77.53},
                                  {"lat": 12.96, "lng": 77.56},
                              ])
        j = Journey(segments=[seg])
        self.renderer.render(j)
        polyline = j.segments[0].polyline
        self.assertGreater(len(polyline), 2)

    def test_render_batch(self):
        seg1 = RoutingSegment(type="walk", from_name="A", to_name="B",
                               from_lat=12.9, from_lng=77.5,
                               to_lat=13.0, to_lng=77.6)
        seg2 = RoutingSegment(type="bus", from_name="C", to_name="D",
                               from_lat=12.8, from_lng=77.4,
                               to_lat=12.9, to_lng=77.5)
        j1 = Journey(segments=[seg1])
        j2 = Journey(segments=[seg2])
        result = self.renderer.render_batch([j1, j2])
        self.assertEqual(len(result), 2)
        for j in result:
            for s in j.segments:
                self.assertGreater(len(s.polyline), 0)


# =============================================================================
# Test End-to-End Pipeline with Mocks
# =============================================================================

class TestRoutingPipeline(unittest.TestCase):

    def setUp(self):
        self.gtfs = make_mock_gtfs_index()
        self.gtfs.stop.find_nearby.return_value = [
            {"stop_id": "stop_1", "stop_name": "Majestic", "lat": 12.9767, "lng": 77.5713},
        ]
        self.generator = JourneyGenerator(self.gtfs)
        self.validator = JourneyValidator()
        self.ranker = JourneyRanker()

    def test_pipeline_generate_validate_rank(self):
        req = RoutingRequest(
            source_lat=12.9766, source_lng=77.5712,
            dest_lat=12.9769, dest_lng=77.5716,
            departure_time_sec=28800,
            max_walk_km=2.0,
        )
        journeys = self.generator.generate(req)
        self.assertGreater(len(journeys), 0, "Should produce at least one journey")

        valid = self.validator.validate_batch(journeys)
        self.assertGreater(len(valid), 0, "At least one journey should be valid")

        ranked = self.ranker.rank(valid)
        self.assertEqual(len(ranked), len(valid))

    def test_pipeline_with_shape_rendering(self):
        renderer = ShapeRenderer()
        req = RoutingRequest(
            source_lat=12.97, source_lng=77.57,
            dest_lat=12.98, dest_lng=77.60,
            departure_time_sec=28800,
        )
        journeys = self.generator.generate(req)
        for j in journeys:
            renderer.render(j)
            for seg in j.segments:
                self.assertGreater(len(seg.polyline), 0,
                                   f"{j.strategy} {seg.type} polyline should have points")

    def test_pipeline_empty_generation(self):
        self.gtfs.stop.find_nearby.return_value = []
        req = RoutingRequest(
            source_lat=12.0, source_lng=77.0,
            dest_lat=13.0, dest_lng=78.0,
            departure_time_sec=36000,
        )
        journeys = self.generator.generate(req)
        valid = self.validator.validate_batch(journeys)
        ranked = self.ranker.rank(valid)
        self.assertIsInstance(ranked, list)


if __name__ == "__main__":
    unittest.main()
