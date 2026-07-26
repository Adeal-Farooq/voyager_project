class GTFSValidator:
    """Validates the integrity of loaded GTFS data across all files.

    Checks:
      - Foreign key references (stop_times→stops, trips→routes, etc.)
      - Data range validity (coordinates, times, dates)
      - Orphaned records
      - Structural consistency
    """

    def __init__(self):
        self.issues = []
        self.warnings = []
        self._stats = {}

    def validate_all(self, loader, indexes: dict) -> dict:
        self.issues = []
        self.warnings = []

        stop_index = indexes.get("stop")
        trip_index = indexes.get("trip")
        route_index = indexes.get("route")
        shape_index = indexes.get("shape")
        calendar_index = indexes.get("calendar")

        self._validate_stop_references(loader, stop_index)
        self._validate_trip_references(loader, trip_index, route_index, shape_index)
        self._validate_stop_time_references(loader, stop_index, trip_index)
        self._validate_calendar(loader, calendar_index)
        self._validate_coordinates(loader, stop_index)
        self._validate_times(loader)

        return {
            "total_issues": len(self.issues),
            "total_warnings": len(self.warnings),
            "issues": self.issues[:50],
            "warnings": self.warnings[:50],
            "has_errors": len(self.issues) > 0,
        }

    def _validate_stop_references(self, loader, stop_index):
        if not stop_index:
            return

    def _validate_trip_references(self, loader, trip_index, route_index, shape_index):
        if not trip_index:
            return

        all_trip_ids = set(trip_index.get_all_trip_ids())

        missing_routes = 0
        for tid in all_trip_ids:
            t = trip_index.lookup(tid)
            if t and t["route_id"] and route_index:
                if not route_index.lookup(t["route_id"]):
                    missing_routes += 1
                    if missing_routes <= 5:
                        self.issues.append(f"Trip {tid} references unknown route_id: {t['route_id']}")
        if missing_routes > 5:
            self.issues.append(f"... and {missing_routes - 5} more trips with unknown route_id")

        missing_shapes = 0
        for tid in all_trip_ids:
            t = trip_index.lookup(tid)
            if t and t["shape_id"] and shape_index:
                if not shape_index.has_shape(t["shape_id"]):
                    missing_shapes += 1
                    if missing_shapes <= 5:
                        self.warnings.append(f"Trip {tid} references unknown shape_id: {t['shape_id']}")
        if missing_shapes > 5:
            self.warnings.append(f"... and {missing_shapes - 5} more trips with unknown shape_id")

    def _validate_stop_time_references(self, loader, stop_index, trip_index):
        if not trip_index or not stop_index:
            return

        missing_stops = set()
        missing_trips = set()

        for tid in trip_index.get_all_trip_ids():
            trip = trip_index.lookup(tid)
            if not trip:
                continue
            for st in trip["stop_times"]:
                if st["stop_id"]:
                    if not stop_index.lookup(st["stop_id"]):
                        missing_stops.add(st["stop_id"])
                    if st["pickup_type"] == 1 and st["drop_off_type"] == 1:
                        pass

        for tid, entries in loader.stop_times.items():
            if not trip_index.lookup(tid):
                missing_trips.add(tid)

        if missing_stops:
            self.issues.append(f"{len(missing_stops)} stop_time entries reference unknown stop_ids: "
                               f"{list(missing_stops)[:5]}...")
        if missing_trips:
            self.issues.append(f"{len(missing_trips)} stop_time entries reference unknown trip_ids: "
                               f"{list(missing_trips)[:5]}...")

    def _validate_calendar(self, loader, calendar_index):
        if calendar_index:
            cal_issues = calendar_index.validation()
            for ci in cal_issues:
                self.issues.append(ci)

        svc_ids_from_calendar = set(loader.calendar.keys())
        svc_ids_from_trips = set()
        for t in loader.trips.values():
            svc_ids_from_trips.add(t["service_id"])

        orphan_cal = svc_ids_from_calendar - svc_ids_from_trips
        orphan_trip = svc_ids_from_trips - svc_ids_from_calendar
        if orphan_cal:
            self.warnings.append(f"{len(orphan_cal)} service_ids in calendar but not used by any trip")
        if orphan_trip:
            self.warnings.append(f"{len(orphan_trip)} service_ids in trips but not defined in calendar")

    def _validate_coordinates(self, loader, stop_index):
        if not stop_index:
            return

        bangalore_bounds = {"min_lat": 12.8, "max_lat": 13.3, "min_lng": 77.4, "max_lng": 77.9}
        out_of_bounds = 0
        for stop_id, stop in stop_index._stops.items():
            lat, lng = stop["lat"], stop["lng"]
            if not (bangalore_bounds["min_lat"] <= lat <= bangalore_bounds["max_lat"]):
                out_of_bounds += 1
        if out_of_bounds:
            self.warnings.append(f"{out_of_bounds} stops have coordinates outside Bangalore bounds")

    def _validate_times(self, loader):
        over_24h = 0
        for tid, entries in loader.stop_times.items():
            for st in entries:
                parts = st["arrival_time"].split(":")
                if len(parts) == 3:
                    try:
                        h = int(parts[0])
                        if h > 27:
                            over_24h += 1
                            if over_24h <= 3:
                                self.warnings.append(f"Trip {tid}: unusual arrival hour {h}:{parts[1]}")
                    except ValueError:
                        pass
        if over_24h:
            self.warnings.append(f"{over_24h} stop_times have hours > 27")
