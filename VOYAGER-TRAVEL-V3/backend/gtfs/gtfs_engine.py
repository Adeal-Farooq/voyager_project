import os
from datetime import datetime, date
from typing import Optional

from backend.gtfs.gtfs_loader import GTFSLoader
from backend.gtfs.stop_index import StopIndex
from backend.gtfs.trip_index import TripIndex
from backend.gtfs.trip_by_stop_index import TripByStopIndex
from backend.gtfs.route_index import RouteIndex
from backend.gtfs.shape_index import ShapeIndex
from backend.gtfs.transfer_index import TransferIndex
from backend.gtfs.calendar_index import CalendarIndex
from backend.gtfs.fare_index import FareIndex
from backend.gtfs.validator import GTFSValidator
from backend.gtfs.cache import GTFSBinaryCache


class GTFSIndex:
    """Orchestrator that loads GTFS data and builds all indexes.

    This is the single entry point for the GTFS data layer.
    Every future routing algorithm accesses GTFS data through this class.
    """

    def __init__(self):
        self.loader: Optional[GTFSLoader] = None
        self.stop: Optional[StopIndex] = None
        self.trip: Optional[TripIndex] = None
        self.trip_by_stop: Optional[TripByStopIndex] = None
        self.route: Optional[RouteIndex] = None
        self.shape: Optional[ShapeIndex] = None
        self.transfer: Optional[TransferIndex] = None
        self.calendar: Optional[CalendarIndex] = None
        self.fare: Optional[FareIndex] = None
        self._validator = GTFSValidator()
        self._validation_result = {}
        self._stats = {}
        self._built = False

    def load_and_build(self, zip_path: str = None, use_cache: bool = True) -> bool:
        if zip_path is None:
            from backend.core.config import settings
            zip_path = os.path.join(settings.DATA_CACHE_DIR, "bmtc_gtfs.zip")

        cache = GTFSBinaryCache()

        if use_cache and cache.is_valid("full_index", zip_path):
            loaded = cache.load("full_index")
            if loaded:
                self._restore_from_cache(loaded)
                self._built = True
                return True

        self.loader = GTFSLoader()
        if not self.loader.load(zip_path):
            return False

        self.stop = StopIndex()
        self.stop.build(self.loader.stops)

        self.trip = TripIndex()
        self.trip.build(self.loader.trips, self.loader.stop_times)

        self.trip_by_stop = TripByStopIndex()
        self.trip_by_stop.build(self.loader.stop_times)

        self.route = RouteIndex()
        self.route.build(self.loader.routes)

        self.shape = ShapeIndex()
        self.shape.build(self.loader.shapes)

        self.transfer = TransferIndex()
        self.transfer.build(self.loader.transfers)

        self.calendar = CalendarIndex()
        self.calendar.build(self.loader.calendar, self.loader.calendar_dates)

        self.fare = FareIndex()
        self.fare.build(self.loader.fare_attributes, self.loader.fare_rules)

        indexes = {
            "stop": self.stop,
            "trip": self.trip,
            "route": self.route,
            "shape": self.shape,
            "calendar": self.calendar,
        }
        self._validation_result = self._validator.validate_all(self.loader, indexes)
        self._stats = self._compute_statistics()

        if use_cache:
            cache.save("full_index", self._serialize_for_cache(), zip_path)

        self._built = True
        return True

    def get_statistics(self) -> dict:
        return dict(self._stats)

    def get_validation(self) -> dict:
        return dict(self._validation_result)

    def is_loaded(self) -> bool:
        return self._built

    def _compute_statistics(self) -> dict:
        stats = {}
        if self.loader:
            stats.update(self.loader.get_statistics())
        if self.stop:
            stats["stop_index"] = self.stop.statistics()
        if self.trip:
            stats["trip_index"] = self.trip.statistics()
        if self.trip_by_stop:
            stats["trip_by_stop_index"] = self.trip_by_stop.statistics()
        if self.route:
            stats["route_index"] = self.route.statistics()
        if self.shape:
            stats["shape_index"] = self.shape.statistics()
        if self.transfer:
            stats["transfer_index"] = self.transfer.statistics()
        if self.calendar:
            stats["calendar_index"] = self.calendar.statistics()
        if self.fare:
            stats["fare_index"] = self.fare.statistics()
        if self._validation_result:
            stats["validation"] = {
                "total_issues": self._validation_result.get("total_issues", 0),
                "total_warnings": self._validation_result.get("total_warnings", 0),
            }
        return stats

    def _serialize_for_cache(self) -> dict:
        return {
            "loader": self.loader,
            "stop": self.stop,
            "trip": self.trip,
            "trip_by_stop": self.trip_by_stop,
            "route": self.route,
            "shape": self.shape,
            "transfer": self.transfer,
            "calendar": self.calendar,
            "fare": self.fare,
            "validation": self._validation_result,
            "stats": self._stats,
        }

    def _restore_from_cache(self, data: dict):
        self.loader = data.get("loader")
        self.stop = data.get("stop")
        self.trip = data.get("trip")
        self.trip_by_stop = data.get("trip_by_stop")
        self.route = data.get("route")
        self.shape = data.get("shape")
        self.transfer = data.get("transfer")
        self.calendar = data.get("calendar")
        self.fare = data.get("fare")
        self._validation_result = data.get("validation", {})
        self._stats = data.get("stats", {})

    def _sanitize(self, text: str) -> str:
        return text.encode("ascii", "replace").decode("ascii")

    def print_startup_report(self):
        stats = self.get_statistics()
        val = self.get_validation()

        lines = []
        border = "=" * 60
        lines.append(border)
        lines.append("  GTFS ENGINE - STARTUP REPORT")
        lines.append(border)
        lines.append(f"  Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("")

        feed_info = self.loader.feed_info if self.loader else {}
        if feed_info:
            lines.append(f"  Feed: {self._sanitize(feed_info.get('feed_publisher_name', 'Unknown'))}")
            lines.append(f"  Period: {feed_info.get('feed_start_date', '?')} -> {feed_info.get('feed_end_date', '?')}")
            lines.append(f"  Version: {feed_info.get('feed_version', '?')}")
            lines.append("")

        lines.append("  +----------------------------------------------------------+")
        lines.append("  |                   LOADER STATISTICS                       |")
        lines.append("  +----------------------------------------------------------+")
        lines.append(f"  |  Total Stops        |  {stats.get('stop_count', 0):>8d}                        |")
        lines.append(f"  |  Total Routes       |  {stats.get('route_count', 0):>8d}                        |")
        lines.append(f"  |  Total Trips        |  {stats.get('trip_count', 0):>8d}                        |")
        lines.append(f"  |  Total Stop Times   |  {stats.get('stop_time_count', 0):>8d}                        |")
        lines.append(f"  |  Total Shapes       |  {stats.get('shape_count', 0):>8d}                        |")
        lines.append(f"  |  Total Transfers    |  {stats.get('transfer_count', 0):>8d}                        |")
        lines.append(f"  |  Total Services     |  {stats.get('calendar_count', 0):>8d}                        |")
        lines.append(f"  |  Total Fare Rules   |  {stats.get('fare_rule_count', 0):>8d}                        |")

        if stats.get("missing_files"):
            lines.append(f"  |  Missing Files      |  {', '.join(stats['missing_files']):28s} |")

        lines.append("  +----------------------------------------------------------+")
        lines.append("  |                   INDEX STATISTICS                        |")
        lines.append("  +----------------------------------------------------------+")

        si = stats.get("stop_index", {})
        if si:
            lines.append(f"  |  StopIndex          |  {si.get('total_stops', 0):>8d} stops, {si.get('unique_names', 0):>8d} names      |")

        ti = stats.get("trip_index", {})
        if ti:
            lines.append(f"  |  TripIndex          |  {ti.get('total_trips', 0):>8d} trips, {ti.get('total_stop_times', 0):>8d} times     |")

        tbs = stats.get("trip_by_stop_index", {})
        if tbs:
            lines.append(f"  |  TripByStopIndex    |  {tbs.get('total_stops_with_trips', 0):>8d} stops, {tbs.get('total_entries', 0):>8d} entries |")

        ri = stats.get("route_index", {})
        if ri:
            lines.append(f"  |  RouteIndex         |  {ri.get('total_routes', 0):>8d} routes, {ri.get('unique_short_names', 0):>8d} numbers   |")

        si2 = stats.get("shape_index", {})
        if si2:
            lines.append(f"  |  ShapeIndex         |  {si2.get('total_shapes', 0):>8d} shapes, {si2.get('total_points', 0):>8d} points      |")

        tri = stats.get("transfer_index", {})
        if tri:
            lines.append(f"  |  TransferIndex      |  {tri.get('total_transfers', 0):>8d} transfers, {tri.get('unique_from_stops', 0):>8d} from stops |")

        ci = stats.get("calendar_index", {})
        if ci:
            lines.append(f"  |  CalendarIndex      |  {ci.get('total_services', 0):>8d} services                    |")

        fi = stats.get("fare_index", {})
        if fi:
            lines.append(f"  |  FareIndex          |  {fi.get('total_fare_attributes', 0):>8d} fares, {fi.get('total_fare_rules', 0):>8d} rules     |")

        lines.append("  +----------------------------------------------------------+")
        lines.append("  |                   VALIDATION                              |")
        lines.append("  +----------------------------------------------------------+")

        v = stats.get("validation", {})
        lines.append(f"  |  Errors             |  {v.get('total_issues', 0):>8d}                            |")
        lines.append(f"  |  Warnings           |  {v.get('total_warnings', 0):>8d}                            |")

        lines.append("  +----------------------------------------------------------+")

        for issue in self._validation_result.get("issues", [])[:5]:
            lines.append(f"  !  {self._sanitize(issue)}")
        for warn in self._validation_result.get("warnings", [])[:5]:
            lines.append(f"  i  {self._sanitize(warn)}")

        lines.append("")
        lines.append(border)

        text = "\n".join(lines)
        print(self._sanitize(text))


gtfs_index = GTFSIndex()
