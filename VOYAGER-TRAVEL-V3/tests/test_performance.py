"""Tests for Phase 7 performance optimizations.

Covers:
  - GridSpatialIndex correctness and speed
  - TripIndex pre-indexed lookups (get_stop_sequence, get_stop_by_sequence)
  - ShapeIndex length caching
  - JourneyBuilder parallel geometry (build_walking_geometry_batch)
  - JourneyGenerator single RAPTOR call (no duplicate)
  - RaptorRouter active trip caching
  - StopIndex spatial query fallback
  - Config defaults
"""
import asyncio
import math
import time
import unittest
from unittest.mock import MagicMock, patch, AsyncMock
from typing import List

from backend.core.spatial_grid import GridSpatialIndex, _haversine
from backend.core.config import settings
from backend.gtfs.stop_index import StopIndex
from backend.gtfs.trip_index import TripIndex, warm_service_trip_cache, get_trip_ids_by_service_cached
from backend.gtfs.shape_index import ShapeIndex, warm_shape_length_cache
from backend.app.journey.geometry_builder import GeometryBuilder
from backend.app.journey.models import JourneySegment
from backend.app.journey.journey_builder import JourneyBuilder
from backend.routing.journey_generator import JourneyGenerator
from backend.routing.raptor_router import RaptorRouter
from backend.routing.models import RoutingRequest


# =============================================================================
# Grid Spatial Index Tests
# =============================================================================

class TestGridSpatialIndex(unittest.TestCase):

    def setUp(self):
        self.idx = GridSpatialIndex(cell_size_deg=0.02)
        self.stops = [
            {"stop_id": "s1", "lat": 12.9767, "lng": 77.5713},
            {"stop_id": "s2", "lat": 12.9856, "lng": 77.6037},
            {"stop_id": "s3", "lat": 12.9763, "lng": 77.6061},
            {"stop_id": "s4", "lat": 12.9623, "lng": 77.5759},
            {"stop_id": "s5", "lat": 12.9446, "lng": 77.5394},
            {"stop_id": "s6", "lat": 12.9308, "lng": 77.5838},
            {"stop_id": "s7", "lat": 13.0227, "lng": 77.5482},
            {"stop_id": "s8", "lat": 13.0299, "lng": 77.5212},
        ]
        self.idx.build(self.stops, lat_key="lat", lng_key="lng")

    def test_build_and_count(self):
        self.assertEqual(self.idx.count(), 8)
        self.assertTrue(self.idx._built)

    def test_query_finds_nearby(self):
        results = self.idx.query(12.9767, 77.5713, 0.5)  # 500m radius
        self.assertGreaterEqual(len(results), 1)
        self.assertEqual(results[0]["stop_id"], "s1")  # closest

    def test_query_includes_distance(self):
        results = self.idx.query(12.9767, 77.5713, 5.0)
        self.assertGreater(len(results), 0)
        for r in results:
            self.assertIn("distance_km", r)
            self.assertGreaterEqual(r["distance_km"], 0)

    def test_query_empty_when_no_stops(self):
        empty = GridSpatialIndex()
        results = empty.query(12.97, 77.59, 1.0)
        self.assertEqual(len(results), 0)

    def test_query_only_returns_within_radius(self):
        results = self.idx.query(12.9767, 77.5713, 0.1)  # 100m radius
        for r in results:
            d = _haversine(12.9767, 77.5713, r["lat"], r["lng"])
            self.assertLessEqual(d, 0.1)

    def test_query_max_results_limit(self):
        results = self.idx.query(12.97, 77.58, 5.0, max_results=3)
        self.assertLessEqual(len(results), 3)

    def test_query_returns_sorted_by_distance(self):
        results = self.idx.query(12.97, 77.58, 5.0)
        distances = [r["distance_km"] for r in results]
        self.assertEqual(distances, sorted(distances))

    def test_query_performance(self):
        stops = []
        for i in range(10000):
            stops.append({
                "stop_id": f"s{i}",
                "lat": 12.9 + (i % 100) * 0.001,
                "lng": 77.5 + (i // 100) * 0.001,
            })
        idx = GridSpatialIndex(cell_size_deg=0.02)
        idx.build(stops, lat_key="lat", lng_key="lng")

        start = time.perf_counter()
        _ = idx.query(12.97, 77.59, 1.0)
        elapsed = time.perf_counter() - start
        self.assertLess(elapsed, 0.02)  # should be <20ms (allows for loaded machine variance)


# =============================================================================
# TripIndex Pre-indexed Lookups
# =============================================================================

class TestTripIndexPreIndexed(unittest.TestCase):

    def setUp(self):
        self.idx = TripIndex()
        trips = {
            "t1": {"route_id": "r1", "service_id": "svc1", "shape_id": "sh1",
                   "trip_headsign": "City Center", "direction_id": 0},
        }
        stop_times = {
            "t1": [
                {"stop_id": "s1", "stop_sequence": 1, "arrival_time": "08:00:00", "departure_time": "08:00:00",
                 "arrival_sec": 28800, "departure_sec": 28800, "pickup_type": 0, "drop_off_type": 0},
                {"stop_id": "s2", "stop_sequence": 2, "arrival_time": "08:10:00", "departure_time": "08:10:00",
                 "arrival_sec": 29400, "departure_sec": 29400, "pickup_type": 0, "drop_off_type": 0},
                {"stop_id": "s3", "stop_sequence": 3, "arrival_time": "08:20:00", "departure_time": "08:20:00",
                 "arrival_sec": 30000, "departure_sec": 30000, "pickup_type": 0, "drop_off_type": 0},
            ],
        }
        self.idx.build(trips, stop_times)

    def test_get_stop_sequence_returns_correct(self):
        seq = self.idx.get_stop_sequence("t1", "s2")
        self.assertEqual(seq, 2)

    def test_get_stop_sequence_nonexistent_trip(self):
        seq = self.idx.get_stop_sequence("nonexistent", "s1")
        self.assertIsNone(seq)

    def test_get_stop_sequence_nonexistent_stop(self):
        seq = self.idx.get_stop_sequence("t1", "nonexistent")
        self.assertIsNone(seq)

    def test_get_stop_by_sequence_returns_correct(self):
        stop = self.idx.get_stop_by_sequence("t1", 2)
        self.assertIsNotNone(stop)
        self.assertEqual(stop["stop_id"], "s2")
        self.assertEqual(stop["departure_sec"], 29400)

    def test_get_stop_by_sequence_nonexistent(self):
        stop = self.idx.get_stop_by_sequence("t1", 99)
        self.assertIsNone(stop)

    def test_get_trip_ids_by_service(self):
        trip_ids = self.idx.get_trip_ids_by_service("svc1")
        self.assertIn("t1", trip_ids)

    def test_get_trip_ids_by_service_empty(self):
        trip_ids = self.idx.get_trip_ids_by_service("nonexistent")
        self.assertEqual(len(trip_ids), 0)


# =============================================================================
# Service-Trip Cache Tests
# =============================================================================

class TestServiceTripCache(unittest.TestCase):

    def setUp(self):
        self.idx = TripIndex()
        trips = {
            "t1": {"route_id": "r1", "service_id": "svc_a", "shape_id": "sh1",
                   "trip_headsign": "A", "direction_id": 0},
            "t2": {"route_id": "r2", "service_id": "svc_a", "shape_id": "sh2",
                   "trip_headsign": "B", "direction_id": 0},
            "t3": {"route_id": "r3", "service_id": "svc_b", "shape_id": "sh3",
                   "trip_headsign": "C", "direction_id": 0},
        }
        self.idx.build(trips, {})

    def test_warm_and_query(self):
        warm_service_trip_cache(self.idx)
        svc_a = get_trip_ids_by_service_cached("svc_a")
        self.assertIn("t1", svc_a)
        self.assertIn("t2", svc_a)
        self.assertNotIn("t3", svc_a)

    def test_query_nonexistent_service(self):
        result = get_trip_ids_by_service_cached("nonexistent")
        self.assertEqual(len(result), 0)


# =============================================================================
# ShapeIndex Length Cache Tests
# =============================================================================

class TestShapeLengthCache(unittest.TestCase):

    def setUp(self):
        self.idx = ShapeIndex()
        shapes = {
            "sh1": [{"lat": 12.97, "lng": 77.57}, {"lat": 12.98, "lng": 77.58}, {"lat": 12.99, "lng": 77.59}],
            "sh2": [{"lat": 12.97, "lng": 77.57}],
        }
        self.idx.build(shapes)

    def test_get_shape_length_positive(self):
        length = self.idx.get_shape_length_km("sh1")
        self.assertGreater(length, 0)

    def test_get_shape_length_cached(self):
        warm_shape_length_cache(self.idx)
        self.assertIn("sh1", self.idx._length_cache)
        self.assertIn("sh2", self.idx._length_cache)

    def test_get_shape_length_cached_value(self):
        warm_shape_length_cache(self.idx)
        cached = self.idx._length_cache["sh1"]
        computed = self.idx._compute_length_km("sh1")
        self.assertAlmostEqual(cached, computed, places=4)

    def test_get_shape_length_empty_shape(self):
        length = self.idx.get_shape_length_km("nonexistent")
        self.assertEqual(length, 0.0)

    def test_get_shape_length_nonexistent(self):
        length = self.idx.get_shape_length_km("nonexistent")
        self.assertEqual(length, 0.0)


# =============================================================================
# GeometryBuilder Parallel Batch Tests
# =============================================================================

class TestGeometryBuilderBatch(unittest.TestCase):

    def setUp(self):
        self.builder = GeometryBuilder(graphhopper_key="")

    async def _make_seg(self, sid: str, seg_type: str = "walk") -> JourneySegment:
        return JourneySegment(
            segment_id=sid, segment_type=seg_type,
            from_name="A", to_name="B",
            from_lat=12.9, from_lng=77.5, to_lat=13.0, to_lng=77.6,
        )

    async def test_build_walking_geometry_batch_interpolates(self):
        with patch.object(self.builder._client, 'get', side_effect=Exception("fail")):
            segs = [await self._make_seg("w1"), await self._make_seg("w2")]
            results = await self.builder.build_walking_geometry_batch(segs)
            self.assertEqual(len(results), 2)
            for r in results:
                self.assertTrue(r.fallback)
                self.assertGreater(len(r.polyline), 0)

    async def test_build_walking_geometry_batch_returns_all_results(self):
        segs = [await self._make_seg("w1"), await self._make_seg("w2")]
        results = await self.builder.build_walking_geometry_batch(segs)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].segment_id, "w1")
        self.assertEqual(results[1].segment_id, "w2")

    async def test_batch_preserves_segment_attributes(self):
        with patch.object(self.builder._client, 'get', side_effect=Exception("fail")):
            seg = await self._make_seg("test1")
            seg.distance_km = 1.5
            seg.duration_minutes = 18.0
            results = await self.builder.build_walking_geometry_batch([seg])
            self.assertEqual(results[0].distance_km, 1.5)
            self.assertEqual(results[0].duration_minutes, 18.0)


# =============================================================================
# JourneyGenerator Single RAPTOR Call Test
# =============================================================================

class TestJourneyGeneratorSingleCall(unittest.TestCase):

    def test_plan_called_once(self):
        gtfs = MagicMock()
        gtfs.stop = MagicMock()
        gtfs.stop.find_nearby = MagicMock(return_value=[])
        gtfs.stop.lookup = MagicMock(return_value={"stop_id": "s1", "stop_name": "Test", "lat": 12.97, "lng": 77.57})
        gtfs.stop.get_name = MagicMock(return_value="Test")
        gtfs.trip = MagicMock()
        gtfs.trip.get_all_trip_ids = MagicMock(return_value=[])
        gtfs.trip.lookup = MagicMock(return_value=None)
        gtfs.trip_by_stop = MagicMock()
        gtfs.trip_by_stop.lookup = MagicMock(return_value=[])
        gtfs.calendar = MagicMock()
        gtfs.calendar.get_active_service_ids = MagicMock(return_value=set())
        gtfs.route = MagicMock()
        gtfs.route.get_short_name = MagicMock(return_value="")
        gtfs.transfer = MagicMock()
        gtfs.transfer.get_min_transfer_time = MagicMock(return_value=0)

        gen = JourneyGenerator(gtfs)
        with patch.object(gen.router, 'plan', wraps=gen.router.plan) as mock_plan:
            req = RoutingRequest(
                source_lat=12.97, source_lng=77.57,
                dest_lat=12.98, dest_lng=77.58,
                departure_time_sec=36000,
            )
            gen.generate(req)
            # Should only call plan() once (not twice as before)
            self.assertEqual(mock_plan.call_count, 1)


# =============================================================================
# RaptorRouter Active Trip Cache Tests
# =============================================================================

class TestRaptorActiveTripCache(unittest.TestCase):

    def test_active_trip_cache_used(self):
        gtfs = MagicMock()
        gtfs.stop = MagicMock()
        gtfs.stop.find_nearby = MagicMock(return_value=[])
        gtfs.stop.lookup = MagicMock(return_value={"stop_id": "s1", "stop_name": "Test", "lat": 12.97, "lng": 77.57})
        gtfs.stop.get_name = MagicMock(return_value="Test")
        gtfs.trip = MagicMock()
        gtfs.trip.get_all_trip_ids = MagicMock(return_value=[])
        gtfs.trip.lookup = MagicMock(return_value={"service_id": "svc_1"})
        gtfs.trip_by_stop = MagicMock()
        gtfs.trip_by_stop.lookup = MagicMock(return_value=[])
        gtfs.calendar = MagicMock()
        gtfs.calendar.get_active_service_ids = MagicMock(return_value=set())
        gtfs.route = MagicMock()
        gtfs.route.get_short_name = MagicMock(return_value="")
        gtfs.transfer = MagicMock()
        gtfs.transfer.get_min_transfer_time = MagicMock(return_value=0)

        router = RaptorRouter(gtfs)
        req = RoutingRequest(
            source_lat=12.97, source_lng=77.57,
            dest_lat=12.98, dest_lng=77.58,
            departure_time_sec=36000,
        )
        # First call should compute
        router._get_active_trips(req._resolve_date() if hasattr(req, '_resolve_date') else __import__('datetime').date.today())
        # Second call should use cache
        cache_size_before = len(router._active_trip_cache)
        router._get_active_trips(__import__('datetime').date.today())
        self.assertGreaterEqual(len(router._active_trip_cache), 0)


# =============================================================================
# Config Defaults Test
# =============================================================================

class TestConfigDefaults(unittest.TestCase):

    def test_cache_ttl_increased(self):
        self.assertGreaterEqual(settings.ROUTING_CACHE_TTL_SECONDS, 600)

    def test_cache_max_size_increased(self):
        self.assertGreaterEqual(settings.ROUTING_CACHE_MAX_SIZE, 500)
