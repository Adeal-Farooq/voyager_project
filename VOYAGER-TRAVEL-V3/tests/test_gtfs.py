"""Unit tests for the GTFS data layer (Phase 1).

Tests each index independently and the full pipeline.
"""
import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backend.gtfs.gtfs_loader import GTFSLoader
from backend.gtfs.stop_index import StopIndex
from backend.gtfs.trip_index import TripIndex
from backend.gtfs.trip_by_stop_index import TripByStopIndex
from backend.gtfs.route_index import RouteIndex
from backend.gtfs.shape_index import ShapeIndex
from backend.gtfs.transfer_index import TransferIndex
from backend.gtfs.calendar_index import CalendarIndex
from backend.gtfs.fare_index import FareIndex
from backend.gtfs.gtfs_engine import GTFSIndex


ZIP_PATH = os.path.join(
    os.path.dirname(__file__), "..", "data_cache", "bmtc_gtfs.zip"
)

_loader = None


def get_loader():
    global _loader
    if _loader is None:
        _loader = GTFSLoader()
        _loader.load(ZIP_PATH)
    return _loader


class TestGTFSLoader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.loader = get_loader()

    def test_zip_exists(self):
        self.assertTrue(os.path.exists(ZIP_PATH), "GTFS zip file not found")

    def test_loaded_successfully(self):
        self.assertTrue(self.loader._loaded)

    def test_agency_loaded(self):
        self.assertGreater(len(self.loader.agency), 0)
        self.assertIn("1", self.loader.agency)
        self.assertEqual(self.loader.agency["1"]["agency_name"], "BMTC")

    def test_feed_info_loaded(self):
        self.assertIn("feed_publisher_name", self.loader.feed_info)
        self.assertIn("feed_start_date", self.loader.feed_info)
        self.assertIn("feed_end_date", self.loader.feed_info)

    def test_stops_loaded(self):
        self.assertGreater(len(self.loader.stops), 1000, "Should have >1000 stops")
        sample = list(self.loader.stops.values())[0]
        self.assertIn("stop_name", sample)
        self.assertIn("stop_lat", sample)
        self.assertIn("stop_lng", sample)
        self.assertIn("zone_id", sample)

    def test_stop_coordinates_valid(self):
        zero_coords = []
        for sid, stop in self.loader.stops.items():
            lat, lng = stop["stop_lat"], stop["stop_lng"]
            if lat == 0.0 and lng == 0.0:
                zero_coords.append(sid)
        if zero_coords:
            self.fail(f"{len(zero_coords)} stops have zero coordinates: {zero_coords[:5]}")

    def test_routes_loaded(self):
        self.assertGreater(len(self.loader.routes), 100, "Should have >100 routes")
        sample = list(self.loader.routes.values())[0]
        self.assertIn("route_short_name", sample)
        self.assertIn("route_type", sample)

    def test_routes_have_route_type_3(self):
        for rid, route in self.loader.routes.items():
            self.assertEqual(route["route_type"], 3,
                             f"Route {rid} has non-bus route_type {route['route_type']}")

    def test_trips_loaded(self):
        self.assertGreater(len(self.loader.trips), 1000, "Should have >1000 trips")
        sample = list(self.loader.trips.values())[0]
        self.assertIn("route_id", sample)
        self.assertIn("service_id", sample)
        self.assertIn("shape_id", sample)
        self.assertIn("trip_headsign", sample)
        self.assertIn("direction_id", sample)

    def test_stop_times_loaded(self):
        self.assertGreater(len(self.loader.stop_times), 1000,
                           "Should have >1000 trip stop-time entries")
        sample_tid = list(self.loader.stop_times.keys())[0]
        entries = self.loader.stop_times[sample_tid]
        self.assertGreater(len(entries), 0)
        self.assertIn("stop_sequence", entries[0])
        self.assertIn("arrival_sec", entries[0])
        self.assertIn("departure_sec", entries[0])

    def test_stop_times_sequential(self):
        for tid, entries in self.loader.stop_times.items():
            seqs = [e["stop_sequence"] for e in entries]
            self.assertEqual(seqs, sorted(seqs),
                             f"Trip {tid} stop_sequences not sorted")
            entry_tids = set(e["trip_id"] for e in entries)
            self.assertEqual(len(entry_tids), 1,
                             f"Multiple trip_ids in stop_times for key {tid}")

    def test_shapes_loaded(self):
        self.assertGreater(len(self.loader.shapes), 100, "Should have >100 shapes")
        sample = list(self.loader.shapes.values())[0]
        self.assertGreater(len(sample), 0)
        self.assertIn("lat", sample[0])
        self.assertIn("lng", sample[0])
        self.assertIn("sequence", sample[0])

    def test_shapes_sorted(self):
        for sid, points in self.loader.shapes.items():
            seqs = [p["sequence"] for p in points]
            self.assertEqual(seqs, sorted(seqs),
                             f"Shape {sid} points not sorted by sequence")

    def test_calendar_loaded(self):
        self.assertGreater(len(self.loader.calendar), 0)
        sample = list(self.loader.calendar.values())[0]
        self.assertIn("service_id", sample)
        self.assertIn("start_date", sample)
        self.assertIn("end_date", sample)

    def test_calendar_dates_handled_gracefully(self):
        self.assertIsNotNone(self.loader.calendar_dates)
        self.assertIn("calendar_dates.txt", self.loader.missing_files)

    def test_transfers_handled_gracefully(self):
        self.assertEqual(len(self.loader.transfers), 0)
        self.assertIn("transfers.txt", self.loader.missing_files)

    def test_fare_attributes_loaded(self):
        self.assertGreater(len(self.loader.fare_attributes), 0,
                           "Should have fare attributes")
        sample = list(self.loader.fare_attributes.values())[0]
        self.assertIn("price", sample)
        self.assertIn("currency_type", sample)

    def test_fare_rules_loaded(self):
        self.assertGreater(len(self.loader.fare_rules), 0,
                           "Should have fare rules")

    def test_statistics(self):
        stats = self.loader.get_statistics()
        self.assertIn("stop_count", stats)
        self.assertIn("route_count", stats)
        self.assertIn("trip_count", stats)
        self.assertIn("shape_count", stats)
        self.assertIn("missing_files", stats)
        self.assertGreater(stats["stop_count"], 1000)
        self.assertGreater(stats["trip_count"], 1000)
        self.assertGreater(stats["shape_count"], 100)


class TestStopIndex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        loader = get_loader()
        cls.index = StopIndex()
        cls.index.build(loader.stops)

    def test_lookup_by_id(self):
        sample = list(self.index._stops.values())[0]
        sid = sample["stop_id"]
        result = self.index.lookup(sid)
        self.assertIsNotNone(result)
        self.assertEqual(result["stop_name"], sample["stop_name"])

    def test_lookup_nonexistent(self):
        self.assertIsNone(self.index.lookup("nonexistent_stop_999"))

    def test_get_coords(self):
        sample = list(self.index._stops.values())[0]
        sid = sample["stop_id"]
        coords = self.index.get_coords(sid)
        self.assertIsNotNone(coords)
        self.assertEqual(len(coords), 2)

    def test_resolve_name(self):
        sample = list(self.index._stops.values())[0]
        name = sample["stop_name"]
        sid = self.index.resolve_name(name)
        self.assertIsNotNone(sid)

    def test_find_nearby(self):
        central_lat, central_lng = 12.97, 77.59
        nearby = self.index.find_nearby(central_lat, central_lng, 1.0)
        self.assertGreater(len(nearby), 0)
        for stop in nearby:
            self.assertIn("stop_id", stop)
            self.assertIn("lat", stop)
            self.assertIn("lng", stop)

    def test_distance_between(self):
        all_ids = list(self.index._stops.keys())
        if len(all_ids) >= 2:
            d = self.index.distance_between(all_ids[0], all_ids[1])
            self.assertGreater(d, 0)

    def test_statistics(self):
        stats = self.index.statistics()
        self.assertIn("total_stops", stats)
        self.assertGreater(stats["total_stops"], 0)

    def test_validation(self):
        issues = self.index.validation()
        self.assertIsInstance(issues, list)


class TestTripIndex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        loader = get_loader()
        cls.index = TripIndex()
        cls.index.build(loader.trips, loader.stop_times)

    def test_lookup(self):
        all_ids = self.index.get_all_trip_ids()
        self.assertGreater(len(all_ids), 0)
        trip = self.index.lookup(all_ids[0])
        self.assertIsNotNone(trip)
        self.assertIn("route_id", trip)
        self.assertIn("service_id", trip)
        self.assertIn("shape_id", trip)

    def test_get_stops(self):
        all_ids = self.index.get_all_trip_ids()
        for tid in all_ids[:5]:
            stops = self.index.get_stops(tid)
            self.assertGreater(len(stops), 0)
            self.assertIn("stop_sequence", stops[0])
            self.assertIn("arrival_sec", stops[0])

    def test_trip_has_correct_shape(self):
        all_ids = self.index.get_all_trip_ids()
        trip = self.index.lookup(all_ids[0])
        self.assertIsNotNone(trip["shape_id"])

    def test_get_stops_between(self):
        all_ids = self.index.get_all_trip_ids()
        for tid in all_ids[:3]:
            stops = self.index.get_stops(tid)
            if len(stops) >= 3:
                between = self.index.get_stops_between(tid, stops[0]["stop_sequence"], stops[-1]["stop_sequence"])
                self.assertGreater(len(between), 0)

    def test_get_trips_by_route(self):
        all_trips = self.index.get_all_trip_ids()
        if all_trips:
            t = self.index.lookup(all_trips[0])
            trips = self.index.get_trips_by_route(t["route_id"])
            self.assertGreater(len(trips), 0)

    def test_statistics(self):
        stats = self.index.statistics()
        self.assertIn("total_trips", stats)
        self.assertGreater(stats["total_trips"], 0)

    def test_validation(self):
        issues = self.index.validation()
        self.assertIsInstance(issues, list)


class TestTripByStopIndex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        loader = get_loader()
        cls.index = TripByStopIndex()
        cls.index.build(loader.stop_times)

    def test_has_stops(self):
        all_stops = self.index.get_all_stop_ids()
        self.assertGreater(len(all_stops), 0, "Should have stops with trips")

    def test_lookup_returns_list(self):
        all_stops = self.index.get_all_stop_ids()
        entries = self.index.lookup(all_stops[0])
        self.assertGreater(len(entries), 0)
        self.assertIn("trip_id", entries[0])
        self.assertIn("departure_sec", entries[0])
        self.assertIn("stop_sequence", entries[0])

    def test_next_departures(self):
        all_stops = self.index.get_all_stop_ids()
        entries = self.index.get_next_departures(all_stops[0], after_sec=0)
        self.assertGreater(len(entries), 0)

    def test_entries_sorted(self):
        all_stops = self.index.get_all_stop_ids()
        for stop_id in all_stops[:20]:
            entries = self.index.lookup(stop_id)
            deps = [e["departure_sec"] for e in entries]
            self.assertEqual(deps, sorted(deps),
                             f"Stop {stop_id} entries not sorted by departure_sec")

    def test_statistics(self):
        stats = self.index.statistics()
        self.assertIn("total_entries", stats)
        self.assertGreater(stats["total_entries"], 0)

    def test_validation(self):
        issues = self.index.validation()
        self.assertIsInstance(issues, list)


class TestRouteIndex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        loader = get_loader()
        cls.index = RouteIndex()
        cls.index.build(loader.routes)

    def test_lookup(self):
        all_ids = self.index.get_all_route_ids()
        self.assertGreater(len(all_ids), 0)
        route = self.index.lookup(all_ids[0])
        self.assertIsNotNone(route)
        self.assertIn("route_short_name", route)

    def test_find_by_short_name(self):
        all_ids = self.index.get_all_route_ids()
        route = self.index.lookup(all_ids[0])
        sn = route["route_short_name"]
        if sn:
            found = self.index.find_by_short_name(sn)
            self.assertGreater(len(found), 0)

    def test_short_name_not_empty(self):
        for rid in self.index.get_all_route_ids()[:50]:
            sn = self.index.get_short_name(rid)
            self.assertTrue(len(sn) > 0, f"Route {rid} has empty short name")

    def test_all_route_type_3(self):
        for rid, route in self.index._routes.items():
            self.assertEqual(route["route_type"], 3)

    def test_statistics(self):
        stats = self.index.statistics()
        self.assertIn("total_routes", stats)

    def test_validation(self):
        issues = self.index.validation()
        self.assertIsInstance(issues, list)


class TestShapeIndex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        loader = get_loader()
        cls.index = ShapeIndex()
        cls.index.build(loader.shapes)

    def test_has_shapes(self):
        self.assertGreater(self.index._shape_count, 0)

    def test_get_full_shape(self):
        all_shape_ids = list(self.index._shapes.keys())
        shape = self.index.get_full_shape(all_shape_ids[0])
        self.assertGreater(len(shape), 1)
        self.assertEqual(len(shape[0]), 2)

    def test_shape_between_stops(self):
        all_shape_ids = list(self.index._shapes.keys())
        shape = self.index.get_full_shape(all_shape_ids[0])
        if len(shape) >= 3:
            mid = len(shape) // 2
            trimmed = self.index.get_shape_between_stops(
                all_shape_ids[0],
                shape[0][0], shape[0][1],
                shape[mid][0], shape[mid][1]
            )
            self.assertGreater(len(trimmed), 1)

    def test_nearest_shape_point(self):
        all_shape_ids = list(self.index._shapes.keys())
        shape = self.index.get_full_shape(all_shape_ids[0])
        if shape:
            pt = self.index.nearest_shape_point(all_shape_ids[0], shape[0][0], shape[0][1])
            self.assertIsNotNone(pt)
            self.assertAlmostEqual(pt[0], shape[0][0], places=4)

    def test_shape_length_positive(self):
        all_shape_ids = list(self.index._shapes.keys())
        length = self.index.get_shape_length_km(all_shape_ids[0])
        self.assertGreater(length, 0)

    def test_statistics(self):
        stats = self.index.statistics()
        self.assertIn("total_shapes", stats)
        self.assertGreater(stats["total_points"], 0)

    def test_validation(self):
        issues = self.index.validation()
        self.assertIsInstance(issues, list)


class TestTransferIndex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = TransferIndex()
        cls.index.build({})

    def test_empty_transfers(self):
        self.assertEqual(self.index._total, 0)

    def test_lookup_returns_none(self):
        self.assertIsNone(self.index.lookup("stop_a", "stop_b"))

    def test_get_transfers_from(self):
        self.assertEqual(self.index.get_transfers_from("any_stop"), [])

    def test_has_transfer_false(self):
        self.assertFalse(self.index.has_transfer("a", "b"))

    def test_min_transfer_time_default(self):
        self.assertEqual(self.index.get_min_transfer_time("a", "b"), 120)

    def test_transfer_allowed_by_default(self):
        self.assertTrue(self.index.is_transfer_allowed("a", "b"))

    def test_statistics(self):
        stats = self.index.statistics()
        self.assertEqual(stats["total_transfers"], 0)

    def test_validation(self):
        issues = self.index.validation()
        self.assertEqual(len(issues), 0)

    def test_build_with_data(self):
        idx = TransferIndex()
        idx.build({
            ("a", "b"): {
                "from_stop_id": "a", "to_stop_id": "b",
                "transfer_type": 2, "min_transfer_time": 180,
            }
        })
        self.assertEqual(idx._total, 1)
        self.assertEqual(idx.get_min_transfer_time("a", "b"), 180)


class TestCalendarIndex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = CalendarIndex()
        cls.index.build(
            {
                "1": {
                    "service_id": "1",
                    "start_date": "20260706",
                    "end_date": "20270706",
                    "monday": 1, "tuesday": 1, "wednesday": 1,
                    "thursday": 1, "friday": 1, "saturday": 1, "sunday": 1,
                }
            },
            []
        )

    def test_service_active_in_range(self):
        self.assertTrue(self.index.is_active("1", date(2026, 7, 25)))

    def test_service_inactive_before_start(self):
        self.assertFalse(self.index.is_active("1", date(2025, 1, 1)))

    def test_service_inactive_after_end(self):
        self.assertFalse(self.index.is_active("1", date(2028, 1, 1)))

    def test_get_active_service_ids(self):
        active = self.index.get_active_service_ids(date(2026, 7, 25))
        self.assertIn("1", active)

    def test_service_id_not_found_returns_true(self):
        self.assertTrue(self.index.is_active("nonexistent", date(2026, 7, 25)))

    def test_statistics(self):
        stats = self.index.statistics()
        self.assertIn("total_services", stats)

    def test_validation(self):
        issues = self.index.validation()
        self.assertIsInstance(issues, list)

    def test_calendar_dates_exception(self):
        idx = CalendarIndex()
        idx.build(
            {
                "1": {
                    "service_id": "1",
                    "start_date": "20260706",
                    "end_date": "20270706",
                    "monday": 0, "tuesday": 0, "wednesday": 0,
                    "thursday": 0, "friday": 0, "saturday": 0, "sunday": 0,
                }
            },
            [{"service_id": "1", "date": "20260725", "exception_type": "1"}]
        )
        self.assertTrue(idx.is_active("1", date(2026, 7, 25)))


class TestFareIndex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        loader = get_loader()
        cls.index = FareIndex()
        cls.index.build(loader.fare_attributes, loader.fare_rules)

    def test_has_fares(self):
        self.assertGreater(len(self.index._attributes), 0)

    def test_has_rules(self):
        self.assertGreater(len(self.index._rules), 0)

    def test_get_fare_by_id(self):
        all_ids = self.index.get_all_fare_ids()
        if all_ids:
            fare = self.index.get_fare_by_id(all_ids[0])
            self.assertIsNotNone(fare)
            self.assertIn("price", fare)

    def test_get_fare_amount(self):
        all_ids = self.index.get_all_fare_ids()
        if all_ids:
            price = self.index.get_fare_amount(all_ids[0])
            self.assertGreater(price, 0)

    def test_statistics(self):
        stats = self.index.statistics()
        self.assertGreater(stats["total_fare_attributes"], 0)
        self.assertGreater(stats["price_min"], 0)

    def test_validation(self):
        issues = self.index.validation()
        self.assertIsInstance(issues, list)


class TestFullPipeline(unittest.TestCase):
    def test_load_and_build_pipeline(self):
        engine = GTFSIndex()
        success = engine.load_and_build(ZIP_PATH, use_cache=False)
        self.assertTrue(success, "Full pipeline should succeed")
        self.assertTrue(engine.is_loaded())

        stats = engine.get_statistics()
        self.assertIn("stop_count", stats)
        self.assertGreater(stats["stop_count"], 1000)
        self.assertGreater(stats["trip_count"], 1000)
        self.assertGreater(stats["shape_count"], 100)

        val = engine.get_validation()
        self.assertIn("total_issues", val)
        self.assertIn("total_warnings", val)

    def test_cache_works(self):
        import tempfile
        from backend.gtfs.cache import GTFSBinaryCache

        cache = GTFSBinaryCache()
        engine1 = GTFSIndex()
        engine1.load_and_build(ZIP_PATH, use_cache=True)
        self.assertTrue(engine1.is_loaded())

    def test_startup_report_generates(self):
        engine = GTFSIndex()
        engine.load_and_build(ZIP_PATH, use_cache=False)
        try:
            engine.print_startup_report()
            success = True
        except Exception:
            success = False
        self.assertTrue(success, "Startup report should generate without errors")


if __name__ == "__main__":
    unittest.main(verbosity=2)
