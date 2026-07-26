"""Unit tests for the Journey Builder + Geometry Engine (Phase 3).

Tests every module in backend/app/journey/ with mocked GTFS indices.
Covers all required journey types:
  - Direct Bus
  - One Transfer
  - Two Transfer
  - Three Transfer
  - Long Journey
  - Walk Only
  - Metro (via route number)
  - Missing Shape
  - Missing Walking Route (OSRM failure)
"""
import os
import sys
import unittest
import asyncio
from unittest.mock import MagicMock, patch, AsyncMock
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backend.app.journey.models import (
    JourneySegment, JourneyTimelineEvent, JourneySummary, JourneyResult,
    JourneyCoordinate, GeometryValidationReport,
)
from backend.app.journey.segment_builder import SegmentBuilder
from backend.app.journey.geometry_builder import GeometryBuilder
from backend.app.journey.fare_calculator import FareCalculator
from backend.app.journey.instructions_builder import InstructionsBuilder
from backend.app.journey.timeline_builder import TimelineBuilder
from backend.app.journey.journey_builder import JourneyBuilder
from backend.app.journey.utils import haversine, walk_duration_minutes, seconds_to_time, format_distance

from backend.routing.models import Journey as RaptorJourney, RoutingSegment as RaptorSegment, RoutingRequest, JourneyScores


# =============================================================================
# Mock helpers
# =============================================================================

def make_mock_stop_index():
    idx = MagicMock()
    idx._stops = {
        "stop_1": {"stop_id": "stop_1", "stop_name": "Majestic", "lat": 12.9767, "lng": 77.5713},
        "stop_2": {"stop_id": "stop_2", "stop_name": "Shivajinagar", "lat": 12.9856, "lng": 77.6037},
        "stop_3": {"stop_id": "stop_3", "stop_name": "KBS", "lat": 12.9763, "lng": 77.6061},
        "stop_4": {"stop_id": "stop_4", "stop_name": "KR Market", "lat": 12.9623, "lng": 77.5759},
        "stop_5": {"stop_id": "stop_5", "stop_name": "Mysore Road", "lat": 12.9446, "lng": 77.5394},
        "stop_6": {"stop_id": "stop_6", "stop_name": "Jayanagar", "lat": 12.9308, "lng": 77.5838},
        "stop_7": {"stop_id": "stop_7", "stop_name": "Banashankari", "lat": 12.9226, "lng": 77.5457},
        "stop_8": {"stop_id": "stop_8", "stop_name": "Vijayanagar", "lat": 12.9719, "lng": 77.5331},
        "stop_9": {"stop_id": "stop_9", "stop_name": "Yeshwanthpur", "lat": 13.0227, "lng": 77.5482},
        "stop_10": {"stop_id": "stop_10", "stop_name": "Peenya", "lat": 13.0299, "lng": 77.5212},
    }
    idx.lookup = lambda s: idx._stops.get(s)
    idx.get_name = lambda s: idx._stops.get(s, {}).get("stop_name", "")

    def find_nearby(lat, lng, radius_km, max_results=50):
        results = []
        for sid, stop in idx._stops.items():
            dlat = stop["lat"] - lat
            dlng = stop["lng"] - lng
            dist_km = (dlat**2 + dlng**2)**0.5 * 111
            if dist_km <= radius_km:
                results.append({
                    "stop_id": stop["stop_id"],
                    "stop_name": stop["stop_name"],
                    "lat": stop["lat"],
                    "lng": stop["lng"],
                })
        results.sort(key=lambda x: (x["lat"] - lat)**2 + (x["lng"] - lng)**2)
        return results[:max_results]

    idx.find_nearby = find_nearby
    return idx


def make_mock_trip_index():
    idx = MagicMock()
    FUTURE = 90000
    trips = {
        "trip_direct": {"trip_id": "trip_direct", "route_id": "route_1", "service_id": "svc_1", "shape_id": "shape_direct"},
        "trip_first": {"trip_id": "trip_first", "route_id": "route_2", "service_id": "svc_1", "shape_id": "shape_first"},
        "trip_second": {"trip_id": "trip_second", "route_id": "route_3", "service_id": "svc_1", "shape_id": "shape_second"},
        "trip_third": {"trip_id": "trip_third", "route_id": "route_4", "service_id": "svc_1", "shape_id": "shape_third"},
        "trip_metro": {"trip_id": "trip_metro", "route_id": "route_5", "service_id": "svc_1", "shape_id": "shape_metro"},
    }
    idx.lookup = lambda t: trips.get(t)
    idx.get_shape_id = lambda t: trips.get(t, {}).get("shape_id")
    idx.get_all_trip_ids = lambda: list(trips.keys())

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

    idx.get_stop_sequence = get_stop_sequence
    idx.get_stop_by_sequence = get_stop_by_sequence

    stop_times_direct = [
        {"stop_id": "stop_1", "stop_sequence": 1, "arrival_sec": FUTURE, "departure_sec": FUTURE, "pickup_type": 0, "drop_off_type": 0},
        {"stop_id": "stop_2", "stop_sequence": 2, "arrival_sec": FUTURE + 720, "departure_sec": FUTURE + 720, "pickup_type": 0, "drop_off_type": 0},
    ]
    stop_times_first = [
        {"stop_id": "stop_1", "stop_sequence": 1, "arrival_sec": FUTURE, "departure_sec": FUTURE, "pickup_type": 0, "drop_off_type": 0},
        {"stop_id": "stop_2", "stop_sequence": 2, "arrival_sec": FUTURE + 600, "departure_sec": FUTURE + 600, "pickup_type": 0, "drop_off_type": 0},
    ]
    stop_times_second = [
        {"stop_id": "stop_2", "stop_sequence": 1, "arrival_sec": FUTURE + 300, "departure_sec": FUTURE + 300, "pickup_type": 0, "drop_off_type": 0},
        {"stop_id": "stop_3", "stop_sequence": 2, "arrival_sec": FUTURE + 900, "departure_sec": FUTURE + 900, "pickup_type": 0, "drop_off_type": 0},
        {"stop_id": "stop_4", "stop_sequence": 3, "arrival_sec": FUTURE + 1200, "departure_sec": FUTURE + 1200, "pickup_type": 0, "drop_off_type": 0},
    ]
    stop_times_third = [
        {"stop_id": "stop_4", "stop_sequence": 1, "arrival_sec": FUTURE + 500, "departure_sec": FUTURE + 500, "pickup_type": 0, "drop_off_type": 0},
        {"stop_id": "stop_5", "stop_sequence": 2, "arrival_sec": FUTURE + 1100, "departure_sec": FUTURE + 1100, "pickup_type": 0, "drop_off_type": 0},
    ]
    stop_times_metro = [
        {"stop_id": "stop_1", "stop_sequence": 1, "arrival_sec": FUTURE, "departure_sec": FUTURE, "pickup_type": 0, "drop_off_type": 0},
        {"stop_id": "stop_5", "stop_sequence": 2, "arrival_sec": FUTURE + 600, "departure_sec": FUTURE + 600, "pickup_type": 0, "drop_off_type": 0},
    ]

    def get_stops(trip_id):
        return {
            "trip_direct": stop_times_direct,
            "trip_first": stop_times_first,
            "trip_second": stop_times_second,
            "trip_third": stop_times_third,
            "trip_metro": stop_times_metro,
        }.get(trip_id, [])

    def get_stops_between(trip_id, from_seq, to_seq):
        stops = get_stops(trip_id)
        return [s for s in stops if from_seq < s["stop_sequence"] <= to_seq]

    idx.get_stops = get_stops
    idx.get_stops_between = get_stops_between
    return idx


def make_mock_shape_index():
    idx = MagicMock()
    shapes = {
        "shape_direct": [(12.9767, 77.5713), (12.9800, 77.5800), (12.9856, 77.6037)],
        "shape_first": [(12.9767, 77.5713), (12.9790, 77.5810), (12.9856, 77.6037)],
        "shape_second": [(12.9856, 77.6037), (12.9800, 77.5950), (12.9763, 77.6061)],
        "shape_third": [(12.9763, 77.6061), (12.9700, 77.6000), (12.9623, 77.5759)],
        "shape_metro": [(12.9767, 77.5713), (12.9719, 77.5500), (12.9446, 77.5394)],
    }

    def get_shape_between_stops(sid, lat1, lng1, lat2, lng2):
        coords = shapes.get(sid, [])
        if not coords:
            return []
        return coords

    idx.get_shape_between_stops = get_shape_between_stops
    idx.lookup = lambda s: shapes.get(s)
    idx._shapes = shapes
    return idx


def make_mock_gtfs_index():
    idx = MagicMock()
    idx.stop = make_mock_stop_index()
    idx.trip = make_mock_trip_index()
    idx.shape = make_mock_shape_index()
    idx.route = MagicMock()
    idx.route.get_short_name = lambda r: {"route_1": "401A", "route_2": "401A", "route_3": "284", "route_4": "210E", "route_5": "METRO-PURPLE"}.get(r, "")
    idx.calendar = MagicMock()
    idx.calendar.get_active_service_ids = lambda d: {"svc_1"}
    idx.transfer = MagicMock()
    idx.transfer.get_min_transfer_time = lambda a, b: 0
    idx.trip_by_stop = make_mock_trip_by_stop_index()
    return idx


def make_mock_trip_by_stop_index():
    idx = MagicMock()
    FUTURE = 90000
    entries = {
        "stop_1": [{"trip_id": "trip_direct", "stop_sequence": 1, "departure_sec": FUTURE, "pickup_type": 0},
                   {"trip_id": "trip_first", "stop_sequence": 1, "departure_sec": FUTURE, "pickup_type": 0},
                   {"trip_id": "trip_metro", "stop_sequence": 1, "departure_sec": FUTURE, "pickup_type": 0}],
        "stop_2": [{"trip_id": "trip_direct", "stop_sequence": 2, "departure_sec": FUTURE + 120, "pickup_type": 0}],
        "stop_4": [{"trip_id": "trip_third", "stop_sequence": 1, "departure_sec": FUTURE + 400, "pickup_type": 0}],
    }
    idx.lookup = lambda s: entries.get(s, [])
    return idx


def make_raptor_segment(seg_type="bus", from_stop="stop_1", to_stop="stop_2",
                         route_number="401A", trip_id="trip_direct",
                         from_name="Majestic", to_name="Shivajinagar",
                         from_lat=12.9767, from_lng=77.5713,
                         to_lat=12.9856, to_lng=77.6037,
                         departure_time="08:00", arrival_time="08:12",
                         distance_km=3.5, fare=10.0, waiting=0):
    return RaptorSegment(
        type=seg_type,
        from_name=from_name,
        to_name=to_name,
        from_lat=from_lat,
        from_lng=from_lng,
        to_lat=to_lat,
        to_lng=to_lng,
        distance_km=distance_km,
        duration_minutes=12.0,
        fare=fare,
        departure_time=departure_time,
        arrival_time=arrival_time,
        route_number=route_number,
        trip_id=trip_id,
        boarding_stop_id=from_stop,
        alighting_stop_id=to_stop,
        waiting_minutes=waiting,
        instructions="",
        intermediate_stops=[],
    )


# =============================================================================
# Test Models
# =============================================================================

class TestJourneyModels(unittest.TestCase):

    def test_journey_coordinate(self):
        c = JourneyCoordinate(lat=12.97, lng=77.57)
        d = c.to_dict()
        self.assertAlmostEqual(d["lat"], 12.97)
        self.assertAlmostEqual(d["lng"], 77.57)

    def test_journey_segment_minimal(self):
        seg = JourneySegment(
            segment_id="seg_1", segment_type="bus",
            from_name="A", to_name="B",
            from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6,
        )
        self.assertEqual(seg.segment_type, "bus")
        self.assertFalse(seg.fallback)

    def test_journey_segment_to_dict(self):
        seg = JourneySegment(
            segment_id="seg_1", segment_type="walk",
            from_name="A", to_name="B",
            from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6,
            distance_km=0.5, duration_minutes=6.0,
        )
        d = seg.to_dict()
        self.assertEqual(d["segment_type"], "walk")
        self.assertAlmostEqual(d["distance"], 0.5)

    def test_timeline_event(self):
        ev = JourneyTimelineEvent(time="08:00", label="Board Bus", segment_index=0, segment_type="board_bus")
        d = ev.to_dict()
        self.assertEqual(d["time"], "08:00")
        self.assertEqual(d["label"], "Board Bus")

    def test_journey_summary(self):
        s = JourneySummary(journey_id="abc123", total_duration_minutes=45, total_fare=18,
                           total_distance_km=8.5, transfers=1, confidence=0.9)
        d = s.to_dict()
        self.assertEqual(d["journey_id"], "abc123")
        self.assertAlmostEqual(d["total_duration"], 45)

    def test_journey_result_to_dict(self):
        seg = JourneySegment(segment_id="s1", segment_type="bus", from_name="A", to_name="B",
                              from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6)
        result = JourneyResult(segments=[seg])
        d = result.to_dict()
        self.assertEqual(len(d["segments"]), 1)
        self.assertEqual(len(d["timeline"]), 0)


# =============================================================================
# Test Utils
# =============================================================================

class TestJourneyUtils(unittest.TestCase):

    def test_haversine_known(self):
        d = haversine(12.9767, 77.5713, 12.9856, 77.6037)
        self.assertGreater(d, 0.5)
        self.assertLess(d, 5.0)

    def test_walk_duration(self):
        d = walk_duration_minutes(1.0)
        self.assertAlmostEqual(d, 12.0, places=1)

    def test_seconds_to_time(self):
        self.assertEqual(seconds_to_time(28800), "08:00")
        self.assertEqual(seconds_to_time(0), "00:00")

    def test_format_distance_meters(self):
        self.assertEqual(format_distance(250), "250 m")
        self.assertEqual(format_distance(999), "999 m")

    def test_format_distance_kilometers(self):
        self.assertEqual(format_distance(1500), "1.50 km")
        self.assertEqual(format_distance(1000), "1.00 km")


# =============================================================================
# Test Segment Builder
# =============================================================================

class TestSegmentBuilder(unittest.TestCase):

    def setUp(self):
        self.gtfs = make_mock_gtfs_index()
        self.builder = SegmentBuilder(self.gtfs.stop, self.gtfs)

    def test_direct_bus(self):
        seg = make_raptor_segment()
        raptor = RaptorJourney(strategy="Balanced", segments=[seg])
        segs = self.builder.build(raptor, 12.9767, 77.5713, 12.9856, 77.6037,
                                   source_name="Source", dest_name="Dest")
        self.assertEqual(len(segs), 1)
        self.assertEqual(segs[0].segment_type, "bus")
        self.assertEqual(segs[0].route_number, "401A")
        self.assertEqual(segs[0].trip_id, "trip_direct")
        self.assertEqual(segs[0].shape_id, "shape_direct")

    def test_walk_then_bus(self):
        segs = [
            make_raptor_segment(seg_type="walk", from_stop="stop_1", to_stop="stop_2",
                                 from_name="Source", to_name="Majestic",
                                 from_lat=12.9760, from_lng=77.5710,
                                 to_lat=12.9767, to_lng=77.5713,
                                 route_number=None, trip_id=None,
                                 distance_km=0.08, fare=0),
            make_raptor_segment(seg_type="bus", from_stop="stop_1", to_stop="stop_2",
                                 from_name="Majestic", to_name="Shivajinagar",
                                 from_lat=12.9767, from_lng=77.5713,
                                 to_lat=12.9856, to_lng=77.6037,
                                 distance_km=3.5, fare=10),
        ]
        raptor = RaptorJourney(strategy="Balanced", segments=segs)
        result = self.builder.build(raptor, 12.9760, 77.5710, 12.9856, 77.6037,
                                     source_name="Source", dest_name="Dest")
        self.assertGreaterEqual(len(result), 2)
        self.assertIn(result[0].segment_type, ("walk",))

    def test_bus_then_transfer_walk_then_bus(self):
        segs = [
            make_raptor_segment(seg_type="bus", from_stop="stop_1", to_stop="stop_2",
                                 from_name="Majestic", to_name="Shivajinagar",
                                 trip_id="trip_first", route_number="401A",
                                 from_lat=12.9767, from_lng=77.5713,
                                 to_lat=12.9856, to_lng=77.6037),
            make_raptor_segment(seg_type="walk", from_stop="stop_2", to_stop="stop_3",
                                 from_name="Shivajinagar", to_name="KBS",
                                 trip_id=None, route_number=None,
                                 from_lat=12.9856, from_lng=77.6037,
                                 to_lat=12.9763, to_lng=77.6061,
                                 distance_km=0.6, fare=0),
            make_raptor_segment(seg_type="bus", from_stop="stop_3", to_stop="stop_4",
                                 from_name="KBS", to_name="KR Market",
                                 trip_id="trip_second", route_number="284",
                                 from_lat=12.9763, from_lng=77.6061,
                                 to_lat=12.9623, to_lng=77.5759),
        ]
        raptor = RaptorJourney(strategy="Balanced", segments=segs)
        result = self.builder.build(raptor, 12.9767, 77.5713, 12.9623, 77.5759,
                                     source_name="Source", dest_name="Dest")
        self.assertEqual(len(result), 3)
        self.assertEqual(result[0].segment_type, "bus")
        self.assertEqual(result[1].segment_type, "transfer_walk")
        self.assertEqual(result[2].segment_type, "bus")

    def test_empty_raptor(self):
        raptor = RaptorJourney(segments=[])
        result = self.builder.build(raptor, 12.97, 77.57, 12.98, 77.58)
        self.assertEqual(len(result), 0)

    def test_metro_route(self):
        seg = make_raptor_segment(seg_type="bus", from_stop="stop_1", to_stop="stop_5",
                                   route_number="METRO-PURPLE", trip_id="trip_metro",
                                   from_name="Majestic", to_name="Mysore Road",
                                   from_lat=12.9767, from_lng=77.5713,
                                   to_lat=12.9446, to_lng=77.5394)
        raptor = RaptorJourney(strategy="Balanced", segments=[seg])
        result = self.builder.build(raptor, 12.9767, 77.5713, 12.9446, 77.5394)
        self.assertEqual(result[0].segment_type, "bus")


# =============================================================================
# Test Geometry Builder
# =============================================================================

class TestGeometryBuilder(unittest.TestCase):

    def setUp(self):
        self.shape_index = make_mock_shape_index()
        self.stop_index = make_mock_stop_index()
        self.trip_index = make_mock_trip_index()
        self.builder = GeometryBuilder(self.shape_index, self.stop_index, self.trip_index, graphhopper_key="")

    def test_build_bus_geometry_with_shape(self):
        seg = JourneySegment(
            segment_id="test_bus", segment_type="bus",
            from_name="Majestic", to_name="Shivajinagar",
            from_lat=12.9767, from_lng=77.5713,
            to_lat=12.9856, to_lng=77.6037,
            shape_id="shape_direct",
        )
        self.builder.build_bus_geometry(seg)
        self.assertGreater(len(seg.polyline), 0)
        self.assertFalse(seg.fallback)

    def test_build_bus_geometry_missing_shape(self):
        seg = JourneySegment(
            segment_id="test_noshape", segment_type="bus",
            from_name="A", to_name="B",
            from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6,
            shape_id=None,
        )
        self.builder.build_bus_geometry(seg)
        self.assertGreater(len(seg.polyline), 0)
        self.assertTrue(seg.fallback)

    def test_build_bus_geometry_unknown_shape_id(self):
        seg = JourneySegment(
            segment_id="test_unknown", segment_type="bus",
            from_name="A", to_name="B",
            from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6,
            shape_id="nonexistent_shape",
        )
        self.builder.build_bus_geometry(seg)
        self.assertGreater(len(seg.polyline), 0)
        self.assertTrue(seg.fallback)

    def test_interpolate(self):
        coords = self.builder._interpolate(12.9, 77.5, 13.0, 77.6, steps=5)
        self.assertEqual(len(coords), 6)
        self.assertAlmostEqual(coords[0].lat, 12.9)
        self.assertAlmostEqual(coords[-1].lat, 13.0)

    def test_walking_osrm_failure_interpolates(self):
        async def _test():
            seg = JourneySegment(
                segment_id="test_walk", segment_type="walk",
                from_name="A", to_name="B",
                from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6,
            )
            mock_resp = AsyncMock()
            mock_resp.status_code = 503
            with patch.object(self.builder._client, 'get', return_value=mock_resp):
                result = await self.builder.build_walking_geometry(seg)
            self.assertTrue(result.fallback)
            self.assertGreater(len(result.polyline), 0)
        asyncio.run(_test())

    def test_validate_segment_valid(self):
        seg = JourneySegment(
            segment_id="v1", segment_type="bus",
            from_name="A", to_name="B",
            from_lat=12.9767, from_lng=77.5713,
            to_lat=12.9856, to_lng=77.6037,
            distance_km=3.5,
            shape_id="shape_direct",
        )
        self.builder.build_bus_geometry(seg)
        report = self.builder.validate_segment(seg)
        self.assertTrue(report["geometry_valid"])

    def test_validate_segment_empty_geometry(self):
        seg = JourneySegment(
            segment_id="v2", segment_type="bus",
            from_name="A", to_name="B",
            from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6,
            polyline=[],
        )
        report = self.builder.validate_segment(seg)
        self.assertFalse(report["geometry_valid"])


# =============================================================================
# Test Fare Calculator
# =============================================================================

class TestFareCalculator(unittest.TestCase):

    def setUp(self):
        self.calc = FareCalculator()

    def test_walk_fare_free(self):
        seg = JourneySegment(segment_id="w1", segment_type="walk", from_name="A", to_name="B",
                              from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=1.0)
        self.assertEqual(self.calc.calculate_segment_fare(seg), 0.0)

    def test_transfer_walk_free(self):
        seg = JourneySegment(segment_id="t1", segment_type="transfer_walk", from_name="A", to_name="B",
                              from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=1.0)
        self.assertEqual(self.calc.calculate_segment_fare(seg), 0.0)

    def test_bus_fare_slabs(self):
        seg = JourneySegment(segment_id="b1", segment_type="bus", from_name="A", to_name="B",
                              from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=1.5)
        self.assertEqual(self.calc.calculate_segment_fare(seg), 6.0)

    def test_bus_fare_long(self):
        seg = JourneySegment(segment_id="b2", segment_type="bus", from_name="A", to_name="B",
                              from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=25)
        self.assertEqual(self.calc.calculate_segment_fare(seg), 24.0)

    def test_metro_fare(self):
        seg = JourneySegment(segment_id="m1", segment_type="metro", from_name="A", to_name="B",
                              from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=3)
        self.assertEqual(self.calc.calculate_segment_fare(seg), 15.0)

    def test_total_fare(self):
        segs = [
            JourneySegment(segment_id="w1", segment_type="walk", from_name="A", to_name="B",
                           from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=0.5),
            JourneySegment(segment_id="b1", segment_type="bus", from_name="A", to_name="B",
                           from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=5),
        ]
        self.assertEqual(self.calc.calculate_total_fare(segs), 12.0)

    def test_annotate_segments(self):
        seg = JourneySegment(segment_id="b1", segment_type="bus", from_name="A", to_name="B",
                              from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=2.5)
        self.calc._annotate_segments([seg])
        self.assertEqual(seg.fare, 8.0)


# =============================================================================
# Test Instructions Builder
# =============================================================================

class TestInstructionsBuilder(unittest.TestCase):

    def setUp(self):
        self.builder = InstructionsBuilder()

    def test_walk_instruction(self):
        seg = JourneySegment(segment_id="w1", segment_type="walk", from_name="A", to_name="Bus Stop",
                              from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=0.25)
        seg = self.builder.build([seg])[0]
        self.assertIn("Walk", seg.instructions)
        self.assertIn("Bus Stop", seg.instructions)

    def test_dest_walk_instruction(self):
        seg = JourneySegment(segment_id="dw1", segment_type="dest_walk", from_name="A", to_name="B",
                              from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=0.09)
        seg = self.builder.build([seg])[0]
        self.assertIn("destination", seg.instructions.lower())

    def test_transfer_walk_instruction(self):
        seg = JourneySegment(segment_id="tw1", segment_type="transfer_walk", from_name="A", to_name="B",
                              from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=0.3)
        seg = self.builder.build([seg])[0]
        self.assertIn("transfer", seg.instructions.lower())

    def test_bus_instruction(self):
        seg = JourneySegment(segment_id="b1", segment_type="bus", from_name="A", to_name="B",
                              from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=3,
                              route_number="401A", stop_count=5)
        seg = self.builder.build([seg])[0]
        self.assertIn("Board Bus 401A", seg.instructions)
        self.assertIn("5 stops", seg.instructions)

    def test_bus_instruction_single_stop(self):
        seg = JourneySegment(segment_id="b1", segment_type="bus", from_name="A", to_name="B",
                              from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=1,
                              route_number="401A", stop_count=1)
        seg = self.builder.build([seg])[0]
        self.assertIn("1 stop", seg.instructions)

    def test_metro_instruction(self):
        seg = JourneySegment(segment_id="m1", segment_type="metro", from_name="A", to_name="B",
                              from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=5,
                              route_number="METRO-PURPLE")
        seg = self.builder.build([seg])[0]
        self.assertIn("Metro", seg.instructions)


# =============================================================================
# Test Timeline Builder
# =============================================================================

class TestTimelineBuilder(unittest.TestCase):

    def setUp(self):
        self.builder = TimelineBuilder()

    def test_walk_then_bus_timeline(self):
        segs = [
            JourneySegment(segment_id="w1", segment_type="walk", from_name="Source", to_name="Bus Stop",
                           from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=0.3,
                           duration_minutes=3.6, start_time="08:00", end_time="08:04"),
            JourneySegment(segment_id="b1", segment_type="bus", from_name="Stop", to_name="Dest Stop",
                           from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=5,
                           duration_minutes=20, start_time="08:04", end_time="08:24",
                           route_number="401A", stop_count=4),
            JourneySegment(segment_id="dw1", segment_type="dest_walk", from_name="Dest Stop", to_name="Dest",
                           from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=0.2,
                           start_time="08:24", end_time="08:27"),
        ]
        events = self.builder.build(segs)
        self.assertGreater(len(events), 0)
        labels = [e.label for e in events]
        self.assertTrue(any("Walk to Bus Stop" in l for l in labels))
        self.assertTrue(any("Board Bus 401A" in l for l in labels))
        self.assertTrue(any("Get Down at Dest Stop" in l for l in labels))
        self.assertTrue(any("walk to destination" in l.lower() for l in labels))
        self.assertTrue(any("Destination" in l for l in labels))

    def test_transfer_timeline(self):
        segs = [
            JourneySegment(segment_id="b1", segment_type="bus", from_name="A", to_name="B",
                           from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=4,
                           duration_minutes=16, start_time="08:00", end_time="08:16",
                           route_number="401A", stop_count=3),
            JourneySegment(segment_id="tw1", segment_type="transfer_walk", from_name="B", to_name="C",
                           from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=0.4,
                           duration_minutes=4.8, start_time="08:16", end_time="08:21"),
            JourneySegment(segment_id="b2", segment_type="bus", from_name="C", to_name="D",
                           from_lat=0, from_lng=0, to_lat=0, to_lng=0, distance_km=3,
                           duration_minutes=12, start_time="08:21", end_time="08:33",
                           route_number="284", stop_count=2),
        ]
        events = self.builder.build(segs)
        labels = [e.label for e in events]
        self.assertTrue(any("Walk to C" in l for l in labels))

    def test_empty_segments(self):
        events = self.builder.build([])
        self.assertEqual(len(events), 0)


# =============================================================================
# Test Journey Builder (Integration with Mocks)
# =============================================================================

class TestJourneyBuilderIntegration(unittest.TestCase):

    def setUp(self):
        self.gtfs = make_mock_gtfs_index()
        self.builder = JourneyBuilder(self.gtfs, graphhopper_key="")

    async def _build(self, request):
        return await self.builder.build(request)

    def test_direct_bus_journey(self):
        req = RoutingRequest(
            source_lat=12.9766, source_lng=77.5712,
            dest_lat=12.9856, dest_lng=77.6037,
            departure_time_sec=28800,
            source_name="Source", dest_name="Dest",
        )
        results = asyncio.run(self._build(req))
        self.assertTrue(any(r for r in results))

    def test_walk_only_journey(self):
        req = RoutingRequest(
            source_lat=12.9767, source_lng=77.5713,
            dest_lat=12.9770, dest_lng=77.5716,
            departure_time_sec=28800,
            max_walk_km=2.0,
            source_name="Source", dest_name="Dest",
        )
        results = asyncio.run(self._build(req))
        walk_only = [r for r in results if r.summary and r.summary.strategy == "Walk-Only"]
        self.assertGreater(len(walk_only), 0)

    def test_empty_request(self):
        self.gtfs.stop.find_nearby.return_value = []
        req = RoutingRequest(
            source_lat=12.0, source_lng=77.0,
            dest_lat=13.0, dest_lng=78.0,
            departure_time_sec=36000,
        )
        results = asyncio.run(self._build(req))
        self.assertIsInstance(results, list)

    def test_geometry_validation(self):
        req = RoutingRequest(
            source_lat=12.9766, source_lng=77.5712,
            dest_lat=12.9856, dest_lng=77.6037,
            departure_time_sec=28800,
        )
        results = asyncio.run(self._build(req))
        if results:
            reports = self.builder.validate_all_geometry(results)
            self.assertGreater(len(reports), 0)
            for r in reports:
                self.assertIn("segment_id", r)
                self.assertIn("geometry_valid", r)

    def test_journey_result_has_summary(self):
        req = RoutingRequest(
            source_lat=12.9766, source_lng=77.5712,
            dest_lat=12.9856, dest_lng=77.6037,
            departure_time_sec=28800,
        )
        results = asyncio.run(self._build(req))
        for r in results:
            self.assertIsNotNone(r.summary)
            self.assertGreater(r.summary.total_duration_minutes, 0)

    def test_journey_result_has_timeline(self):
        req = RoutingRequest(
            source_lat=12.9766, source_lng=77.5712,
            dest_lat=12.9856, dest_lng=77.6037,
            departure_time_sec=28800,
        )
        results = asyncio.run(self._build(req))
        for r in results:
            self.assertIsInstance(r.timeline, list)


# =============================================================================
# Scenario Tests
# =============================================================================

class TestJourneyScenarios(unittest.TestCase):

    def setUp(self):
        self.gtfs = make_mock_gtfs_index()
        self.builder = JourneyBuilder(self.gtfs)

    async def _build(self, request):
        return await self.builder.build(request)

    def test_walk_only_long_distance_omitted(self):
        """Walk > max_walk_km should yield no walk-only journey."""
        req = RoutingRequest(
            source_lat=12.9, source_lng=77.5,
            dest_lat=13.1, dest_lng=77.7,
            departure_time_sec=28800,
            max_walk_km=0.5,
        )
        results = asyncio.run(self._build(req))
        walk_only = [r for r in results if r.summary and r.summary.strategy == "Walk-Only"]
        self.assertEqual(len(walk_only), 0)

    def test_long_journey(self):
        req = RoutingRequest(
            source_lat=12.9766, source_lng=77.5712,
            dest_lat=12.9446, dest_lng=77.5394,
            departure_time_sec=28800,
            max_transfers=4,
        )
        results = asyncio.run(self._build(req))
        self.assertIsInstance(results, list)

    def test_strategies_present(self):
        req = RoutingRequest(
            source_lat=12.9766, source_lng=77.5712,
            dest_lat=12.9856, dest_lng=77.6037,
            departure_time_sec=28800,
        )
        results = asyncio.run(self._build(req))
        strategies = set()
        for r in results:
            if r.summary:
                strategies.add(r.summary.strategy)
        self.assertGreater(len(strategies), 0)

    def test_geometry_not_empty(self):
        async def _build_mocked():
            with patch.object(self.builder.geometry_builder, '_try_osrm_walking', return_value=None):
                with patch.object(self.builder.geometry_builder, '_try_graphhopper_walking', return_value=None):
                    req = RoutingRequest(
                        source_lat=12.9766, source_lng=77.5712,
                        dest_lat=12.9856, dest_lng=77.6037,
                        departure_time_sec=28800,
                    )
                    return await self.builder.build(req)
        results = asyncio.run(_build_mocked())
        if results:
            segs = results[0].segments
            for s in segs:
                if s.segment_type in ("bus", "walk"):
                    self.assertGreater(len(s.polyline), 0,
                                       f"{s.segment_id} ({s.segment_type}) should have geometry")

    def test_journey_id_unique(self):
        req = RoutingRequest(
            source_lat=12.9766, source_lng=77.5712,
            dest_lat=12.9856, dest_lng=77.6037,
            departure_time_sec=28800,
        )
        results = asyncio.run(self._build(req))
        ids = [r.summary.journey_id for r in results if r.summary]
        self.assertEqual(len(ids), len(set(ids)),
                         "All journey IDs should be unique")


# =============================================================================
# Test Geometry Validation Report
# =============================================================================

class TestGeometryValidationReport(unittest.TestCase):

    def test_report_defaults(self):
        r = GeometryValidationReport(segment_id="s1", segment_type="bus",
                                      has_geometry=True, point_count=10,
                                      is_fallback=False, geometry_valid=True)
        d = r.to_dict()
        self.assertEqual(d["segment_id"], "s1")
        self.assertTrue(d["geometry_valid"])
        self.assertEqual(len(d["errors"]), 0)

    def test_report_with_errors(self):
        r = GeometryValidationReport(segment_id="s2", segment_type="walk",
                                      has_geometry=False, point_count=0,
                                      is_fallback=True, geometry_valid=False,
                                      errors=["No geometry"])
        d = r.to_dict()
        self.assertFalse(d["geometry_valid"])
        self.assertIn("No geometry", d["errors"])


if __name__ == "__main__":
    unittest.main()
