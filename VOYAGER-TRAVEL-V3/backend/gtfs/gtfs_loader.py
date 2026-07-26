import csv, io, zipfile, os
from collections import defaultdict

from backend.core.config import settings


class GTFSLoader:
    """Loads all GTFS files from a zip archive.

    Provides raw column-oriented access to each GTFS table.
    Does NOT build indexes — that is the responsibility of GTFSIndex.
    """

    def __init__(self):
        self.zip_path = None
        self._loaded = False

        self.agency = {}
        self.feed_info = {}
        self.stops = {}
        self.routes = {}
        self.trips = {}
        self.stop_times = {}
        self.shapes = {}
        self.calendar = {}
        self.calendar_dates = []
        self.transfers = {}
        self.fare_attributes = {}
        self.fare_rules = []
        self.translations = []

        self.missing_files = []
        self.load_errors = []

    def load(self, zip_path: str = None) -> bool:
        if zip_path is None:
            zip_path = os.path.join(settings.DATA_CACHE_DIR, "bmtc_gtfs.zip")
        self.zip_path = zip_path

        if not os.path.exists(zip_path):
            self.load_errors.append(f"GTFS zip not found: {zip_path}")
            return False

        try:
            with zipfile.ZipFile(zip_path, "r") as z:
                self._load_agency(z)
                self._load_feed_info(z)
                self._load_stops(z)
                self._load_routes(z)
                self._load_trips(z)
                self._load_stop_times(z)
                self._load_shapes(z)
                self._load_calendar(z)
                self._load_calendar_dates(z)
                self._load_transfers(z)
                self._load_fare_attributes(z)
                self._load_fare_rules(z)
                self._load_translations(z)
        except Exception as e:
            self.load_errors.append(f"Failed to load GTFS zip: {e}")
            return False

        self._loaded = True
        return True

    def _open_csv(self, z, filename: str):
        if filename not in z.namelist():
            self.missing_files.append(filename)
            return None
        try:
            return io.TextIOWrapper(z.open(filename, "r"), encoding="utf-8-sig")
        except UnicodeDecodeError:
            try:
                return io.TextIOWrapper(z.open(filename, "r"), encoding="latin-1")
            except Exception:
                return None

    def _read_csv_dicts(self, z, filename: str) -> list[dict]:
        wrapper = self._open_csv(z, filename)
        if wrapper is None:
            return []
        reader = csv.DictReader(wrapper)
        rows = []
        for row in reader:
            cleaned = {k.strip(): v.strip() if v else "" for k, v in row.items()}
            rows.append(cleaned)
        return rows

    def _read_csv_indexed(self, z, filename: str, key_col: str) -> dict:
        rows = self._read_csv_dicts(z, filename)
        indexed = {}
        for row in rows:
            key = row.get(key_col, "").strip()
            if key:
                indexed[key] = row
        return indexed

    def _get_int(self, row: dict, key: str, default=0) -> int:
        v = row.get(key, "").strip()
        if v == "" or v is None:
            return default
        try:
            return int(v)
        except ValueError:
            return default

    def _get_float(self, row: dict, key: str, default=0.0) -> float:
        v = row.get(key, "").strip()
        if v == "" or v is None:
            return default
        try:
            return float(v)
        except ValueError:
            return default

    def _load_agency(self, z):
        self.agency = self._read_csv_indexed(z, "agency.txt", "agency_id")

    def _load_feed_info(self, z):
        rows = self._read_csv_dicts(z, "feed_info.txt")
        self.feed_info = rows[0] if rows else {}

    def _load_stops(self, z):
        for row in self._read_csv_dicts(z, "stops.txt"):
            sid = row.get("stop_id", "").strip()
            if not sid:
                continue
            self.stops[sid] = {
                "stop_id": sid,
                "stop_name": row.get("stop_name", "").strip(),
                "stop_lat": self._get_float(row, "stop_lat"),
                "stop_lng": self._get_float(row, "stop_lon"),
                "zone_id": row.get("zone_id", "").strip(),
                "stop_desc": row.get("stop_desc", "").strip(),
                "wheelchair_boarding": self._get_int(row, "wheelchair_boarding", 0),
                "parent_station": row.get("parent_station", "").strip(),
            }

    def _load_routes(self, z):
        for row in self._read_csv_dicts(z, "routes.txt"):
            rid = row.get("route_id", "").strip()
            if not rid:
                continue
            self.routes[rid] = {
                "route_id": rid,
                "route_short_name": row.get("route_short_name", "").strip(),
                "route_long_name": row.get("route_long_name", "").strip(),
                "route_type": self._get_int(row, "route_type"),
                "agency_id": row.get("agency_id", "").strip(),
                "route_desc": row.get("route_desc", "").strip(),
                "route_color": row.get("route_color", "").strip(),
                "route_text_color": row.get("route_text_color", "").strip(),
            }

    def _load_trips(self, z):
        for row in self._read_csv_dicts(z, "trips.txt"):
            tid = row.get("trip_id", "").strip()
            if not tid:
                continue
            self.trips[tid] = {
                "trip_id": tid,
                "route_id": row.get("route_id", "").strip(),
                "service_id": row.get("service_id", "").strip(),
                "shape_id": row.get("shape_id", "").strip(),
                "trip_headsign": row.get("trip_headsign", "").strip(),
                "direction_id": self._get_int(row, "direction_id"),
                "block_id": row.get("block_id", "").strip(),
                "wheelchair_accessible": self._get_int(row, "wheelchair_accessible", 0),
            }

    def _load_stop_times(self, z):
        wrapper = self._open_csv(z, "stop_times.txt")
        if wrapper is None:
            return
        reader = csv.DictReader(wrapper)

        current_trip_id = None
        current_entries = []

        for row in reader:
            trip_id = row.get("trip_id", "").strip()
            stop_id = row.get("stop_id", "").strip()
            if not trip_id or not stop_id:
                continue

            entry = {
                "trip_id": trip_id,
                "stop_id": stop_id,
                "stop_sequence": self._get_int(row, "stop_sequence"),
                "arrival_time": row.get("arrival_time", "").strip(),
                "departure_time": row.get("departure_time", "").strip(),
                "pickup_type": self._get_int(row, "pickup_type", 0),
                "drop_off_type": self._get_int(row, "drop_off_type", 0),
                "stop_headsign": row.get("stop_headsign", "").strip(),
            }
            entry["arrival_sec"] = self._time_to_sec(entry["arrival_time"])
            entry["departure_sec"] = self._time_to_sec(entry["departure_time"])

            if trip_id != current_trip_id:
                if current_trip_id and current_entries:
                    self.stop_times[current_trip_id] = current_entries
                current_trip_id = trip_id
                current_entries = []

            current_entries.append(entry)

        if current_trip_id and current_entries:
            self.stop_times[current_trip_id] = current_entries

    def _load_shapes(self, z):
        wrapper = self._open_csv(z, "shapes.txt")
        if wrapper is None:
            return
        reader = csv.DictReader(wrapper)

        current_shape_id = None
        current_points = []

        for row in reader:
            shape_id = row.get("shape_id", "").strip()
            if not shape_id:
                continue

            if shape_id != current_shape_id:
                if current_shape_id and current_points:
                    current_points.sort(key=lambda p: p["sequence"])
                    self.shapes[current_shape_id] = current_points
                current_shape_id = shape_id
                current_points = []

            current_points.append({
                "lat": self._get_float(row, "shape_pt_lat"),
                "lng": self._get_float(row, "shape_pt_lon"),
                "sequence": self._get_int(row, "shape_pt_sequence"),
                "dist_traveled": self._get_float(row, "shape_dist_traveled"),
            })

        if current_shape_id and current_points:
            current_points.sort(key=lambda p: p["sequence"])
            self.shapes[current_shape_id] = current_points

    def _load_calendar(self, z):
        for row in self._read_csv_dicts(z, "calendar.txt"):
            sid = row.get("service_id", "").strip()
            if not sid:
                continue
            self.calendar[sid] = {
                "service_id": sid,
                "monday": self._get_int(row, "monday"),
                "tuesday": self._get_int(row, "tuesday"),
                "wednesday": self._get_int(row, "wednesday"),
                "thursday": self._get_int(row, "thursday"),
                "friday": self._get_int(row, "friday"),
                "saturday": self._get_int(row, "saturday"),
                "sunday": self._get_int(row, "sunday"),
                "start_date": row.get("start_date", "").strip(),
                "end_date": row.get("end_date", "").strip(),
            }

    def _load_calendar_dates(self, z):
        self.calendar_dates = self._read_csv_dicts(z, "calendar_dates.txt")

    def _load_transfers(self, z):
        for row in self._read_csv_dicts(z, "transfers.txt"):
            from_id = row.get("from_stop_id", "").strip()
            to_id = row.get("to_stop_id", "").strip()
            if not from_id or not to_id:
                continue
            key = (from_id, to_id)
            self.transfers[key] = {
                "from_stop_id": from_id,
                "to_stop_id": to_id,
                "transfer_type": self._get_int(row, "transfer_type", 0),
                "min_transfer_time": self._get_int(row, "min_transfer_time", 0),
            }

    def _load_fare_attributes(self, z):
        for row in self._read_csv_dicts(z, "fare_attributes.txt"):
            fid = row.get("fare_id", "").strip()
            if not fid:
                continue
            raw_price = row.get("price", "0").strip()
            try:
                price = float(raw_price) if raw_price else 0.0
            except ValueError:
                price = 0.0
            self.fare_attributes[fid] = {
                "fare_id": fid,
                "price": price,
                "currency_type": row.get("currency_type", "INR").strip(),
                "payment_method": self._get_int(row, "payment_method", 0),
                "transfers": self._get_int(row, "transfers", -1),
                "transfer_duration": self._get_int(row, "transfer_duration", 0),
                "agency_id": row.get("agency_id", "").strip(),
            }

    def _load_fare_rules(self, z):
        for row in self._read_csv_dicts(z, "fare_rules.txt"):
            self.fare_rules.append({
                "fare_id": row.get("fare_id", "").strip(),
                "route_id": row.get("route_id", "").strip(),
                "origin_id": row.get("origin_id", "").strip(),
                "destination_id": row.get("destination_id", "").strip(),
                "contains_id": row.get("contains_id", "").strip(),
            })

    def _load_translations(self, z):
        self.translations = self._read_csv_dicts(z, "translations.txt")

    def _time_to_sec(self, t: str) -> int:
        if not t or t == "":
            return 0
        parts = t.split(":")
        try:
            if len(parts) == 3:
                h, m, s = int(parts[0]), int(parts[1]), int(parts[2])
                return h * 3600 + m * 60 + s
            elif len(parts) == 2:
                h, m = int(parts[0]), int(parts[1])
                return h * 3600 + m * 60
        except ValueError:
            return 0
        return 0

    def get_statistics(self) -> dict:
        route_types = defaultdict(int)
        for r in self.routes.values():
            route_types[r["route_type"]] += 1

        total_stop_times = sum(len(entries) for entries in self.stop_times.values())
        total_shape_points = sum(len(pts) for pts in self.shapes.values())

        return {
            "agency_count": len(self.agency),
            "stop_count": len(self.stops),
            "route_count": len(self.routes),
            "trip_count": len(self.trips),
            "stop_time_count": total_stop_times,
            "shape_count": len(self.shapes),
            "shape_point_count": total_shape_points,
            "calendar_count": len(self.calendar),
            "calendar_date_count": len(self.calendar_dates),
            "transfer_count": len(self.transfers),
            "fare_attribute_count": len(self.fare_attributes),
            "fare_rule_count": len(self.fare_rules),
            "translation_count": len(self.translations),
            "route_type_breakdown": dict(route_types),
            "missing_files": self.missing_files,
            "load_errors": self.load_errors,
        }
