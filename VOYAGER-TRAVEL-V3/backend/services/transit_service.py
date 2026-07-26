import httpx, asyncio, math
from geopy.distance import geodesic
from backend.core.config import settings
from backend.core.database import db

_gtfs = None
def _ensure_gtfs():
    global _gtfs
    if _gtfs is None:
        from backend.services.gtfs_service import gtfs_loader
        gtfs_loader.load()
        _gtfs = gtfs_loader
    return _gtfs

# Common train routes across Karnataka (major pairs with real train data)
# Format: (from_normalized, to_normalized) -> [(number, name, departure, arrival), ...]
_TRAIN_DATA = {
    ("bengaluru", "mysuru"): [
        ("16517", "KSR Bengaluru - Mysuru Kannada Express", "06:45", "09:25"),
        ("12613", "Shatabdi Express", "11:00", "13:00"),
        ("12007", "Shatabdi Express", "14:00", "16:00"),
        ("16535", "Gol Gumbaz Express", "07:45", "10:25"),
        ("16232", "Mysuru Express", "12:30", "15:10"),
    ],
    ("mysuru", "bengaluru"): [
        ("16518", "Mysuru - KSR Bengaluru Kannada Express", "06:00", "08:40"),
        ("12614", "Shatabdi Express", "14:30", "16:30"),
        ("12008", "Shatabdi Express", "06:30", "08:30"),
        ("16536", "Gol Gumbaz Express", "16:00", "18:40"),
        ("16231", "Mysuru Express", "05:30", "08:10"),
    ],
    ("bengaluru", "hubballi"): [
        ("17325", "Vishwamanava Express", "15:00", "22:30"),
        ("16589", "Rani Chennamma Express", "22:00", "06:30"),
    ],
    ("hubballi", "bengaluru"): [
        ("17326", "Vishwamanava Express", "06:00", "13:30"),
        ("16590", "Rani Chennamma Express", "20:00", "04:30"),
    ],
    ("bengaluru", "mangaluru"): [
        ("16511", "KSR Bengaluru - Kannur Express", "23:30", "09:45"),
        ("16585", "Mokashi Express", "22:15", "08:30"),
    ],
    ("mangaluru", "bengaluru"): [
        ("16512", "Kannur - KSR Bengaluru Express", "17:00", "03:15"),
        ("16586", "Mokashi Express", "19:00", "05:15"),
    ],
    ("bengaluru", "belagavi"): [
        ("17309", "Basava Express", "22:00", "08:30"),
    ],
    ("belagavi", "bengaluru"): [
        ("17310", "Basava Express", "19:00", "05:30"),
    ],
    ("bengaluru", "ballari"): [
        ("16545", "KSR Bengaluru - Ballari Express", "22:30", "06:30"),
    ],
    ("ballari", "bengaluru"): [
        ("16546", "Ballari - KSR Bengaluru Express", "23:00", "07:00"),
    ],
}

def _get_train_options(src_name: str, dst_name: str) -> list:
    """Return train options between two railway stations.
    Returns list of (train_number, name, departure, arrival) for known routes.
    For unknown pairs, generates a reasonable generic option."""
    src_lower = src_name.lower().replace("railway station", "").replace("junction", "").strip()
    dst_lower = dst_name.lower().replace("railway station", "").replace("junction", "").strip()

    # Normalize common names
    name_map = {
        "ksr bengaluru": "bengaluru", "bengaluru": "bengaluru",
        "bengaluru city": "bengaluru", "ksr bangalore": "bengaluru",
        "bengaluru cantonment": "bengaluru", "bengaluru cant": "bengaluru",
        "yasvantpur": "bengaluru", "yesvantpur": "bengaluru", "yashwantpura": "bengaluru",
        "krishnarajapuram": "bengaluru", "whitefield": "bengaluru",
        "mysuru": "mysuru", "mysore": "mysuru", "mysuru junction": "mysuru",
        "hubballi": "hubballi", "hubli": "hubballi", "hubballi junction": "hubballi",
        "mangaluru": "mangaluru", "mangalore": "mangaluru",
        "mangaluru junction": "mangaluru", "mangaluru central": "mangaluru",
        "belagavi": "belagavi", "belgaum": "belagavi",
        "ballari": "ballari", "bellary": "ballari",
        "kalaburagi": "kalaburagi", "gulbarga": "kalaburagi", "kalaburagi junction": "kalaburagi",
        "vijayapura": "vijayapura", "bijapur": "vijayapura",
        "hosapete": "hosapete", "hospet": "hosapete", "hosapete junction": "hosapete",
        "shivamogga": "shivamogga", "shimoga": "shivamogga",
    }

    words = src_lower.split()
    sk = name_map.get(src_lower) or (name_map.get(" ".join(words[:2])) if len(words) >= 2 else None) or name_map.get(words[0], src_lower) if words else src_lower
    words = dst_lower.split()
    dk = name_map.get(dst_lower) or (name_map.get(" ".join(words[:2])) if len(words) >= 2 else None) or name_map.get(words[0], dst_lower) if words else dst_lower

    # Check known routes
    key = (sk, dk)
    key_rev = (dk, sk)
    known = _TRAIN_DATA.get(key, _TRAIN_DATA.get(key_rev, []))
    if known:
        return known

    # No synthetic/generic fallback - only show known routes
    return []

def _safe(val, default=0.0):
    if val is None or (isinstance(val, float) and (math.isnan(val) or math.isinf(val))):
        return default
    return val

def _current_hour() -> int:
    """Get current hour (0-23), respecting test time override."""
    from backend.services.gtfs_service import _now
    return _now().hour

def _is_metro_operating() -> bool:
    """Namma Metro operates ~5:00 AM to 11:00 PM."""
    h = _current_hour()
    return 5 <= h < 23

def _haversine_dist(lat1, lng1, lat2, lng2):
    R = 6371
    dlat = (lat2 - lat1) * math.pi / 180
    dlng = (lng2 - lng1) * math.pi / 180
    a = math.sin(dlat/2)**2 + math.cos(lat1*math.pi/180) * math.cos(lat2*math.pi/180) * math.sin(dlng/2)**2
    return 2 * R * math.asin(math.sqrt(a))

_MAJOR_HUBS = ["majestic", "kempegowda bus station", "kr market", "kbs",
               "shivajinagara", "shivajinagar", "banashankari", "jayanagara",
               "k.r. market", "city market", "platform 10", "platform 11",
               "platform 12", "platform 13", "platform 14"]

def _route_goes_toward_dest(shape_path: list, stop_lat: float, stop_lng: float, dest_lat: float, dest_lng: float,
                             route_name: str = "", gtfs_ref=None) -> bool:
    if not shape_path or len(shape_path) < 2:
        return True
    min_dist = float('inf')
    closest_idx = 0
    for i, (lat, lng) in enumerate(shape_path):
        d = _haversine_dist(lat, lng, stop_lat, stop_lng)
        if d < min_dist:
            min_dist = d
            closest_idx = i
    if closest_idx >= len(shape_path) - 2:
        if len(shape_path) > 0:
            end_dist = _haversine_dist(shape_path[-1][0], shape_path[-1][1], dest_lat, dest_lng)
            start_dist = _haversine_dist(stop_lat, stop_lng, dest_lat, dest_lng)
            if end_dist < start_dist * 0.95:
                return True
        return False
    next_idx = min(closest_idx + 3, len(shape_path) - 1)
    shape_dlat = shape_path[next_idx][0] - shape_path[closest_idx][0]
    shape_dlng = shape_path[next_idx][1] - shape_path[closest_idx][1]
    dest_dlat = dest_lat - stop_lat
    dest_dlng = dest_lng - stop_lng
    s_len = math.sqrt(shape_dlat*shape_dlat + shape_dlng*shape_dlng)
    d_len = math.sqrt(dest_dlat*dest_dlat + dest_dlng*dest_dlng)
    if s_len < 0.0001 or d_len < 0.0001:
        shape_end_dist = _haversine_dist(shape_path[-1][0], shape_path[-1][1], dest_lat, dest_lng)
        start_dist = _haversine_dist(stop_lat, stop_lng, dest_lat, dest_lng)
        return shape_end_dist < start_dist * 0.95
    cos_angle = (shape_dlat*dest_dlat + shape_dlng*dest_dlng) / (s_len * d_len)
    if cos_angle < 0.26:
        if route_name and gtfs_ref:
            route_stops = gtfs_ref.get_route_stops(route_name, limit=50)
            for rs in route_stops:
                rs_lower = rs.get("stop_name", "").lower()
                for hub in _MAJOR_HUBS:
                    if hub in rs_lower:
                        return True
        return False
    start_dist = _haversine_dist(stop_lat, stop_lng, dest_lat, dest_lng)
    end_idx = len(shape_path) - 1
    end_dist = _haversine_dist(shape_path[end_idx][0], shape_path[end_idx][1], dest_lat, dest_lng)
    if end_dist > start_dist * 1.2:
        return False
    return True

def _gtfs_buses_at_stop(stop_name) -> list:
    """Get all bus routes serving a stop from GTFS, with upcoming timings."""
    if not isinstance(stop_name, str):
        return []
    gtfs = _ensure_gtfs()
    return gtfs.get_all_routes_at_stop(stop_name)

def _has_gtfs_route(stop_name) -> bool:
    """Check if a stop has any GTFS bus data."""
    gtfs = _ensure_gtfs()
    if not isinstance(stop_name, str):
        return False
    key = gtfs.resolve_name(stop_name)
    return key is not None

class TransitService:

    def haversine_distance(self, lat1: float, lng1: float, lat2: float, lng2: float) -> float:
        try:
            d = geodesic((lat1, lng1), (lat2, lng2)).km
            return _safe(d, 0.0)
        except:
            return 0.0

    def _find_common_routes(self, src_stop: dict, dest_stop: dict) -> list:
        src_routes = set(src_stop.get("routes", []))
        dest_routes = set(dest_stop.get("routes", []))
        common = sorted(src_routes & dest_routes)
        return common[:5]

    def _add_leg_coords(self, route: dict, slat: float, slng: float, dlat: float, dlng: float):
        for leg in route.get("legs", []):
            fname = leg.get("from", "").lower()
            tname = leg.get("to", "").lower()
            # Look up coordinates from transit database
            if "your location" in fname or fname == slat:
                leg["from_lat"] = slat; leg["from_lng"] = slng
            else:
                stop = db.find_stop_by_name(fname)
                if stop:
                    leg["from_lat"] = stop["lat"]; leg["from_lng"] = stop["lng"]
                else:
                    leg["from_lat"] = slat; leg["from_lng"] = slng
            if "destination" in tname or tname == dlat:
                leg["to_lat"] = dlat; leg["to_lng"] = dlng
            else:
                stop = db.find_stop_by_name(tname)
                if stop:
                    leg["to_lat"] = stop["lat"]; leg["to_lng"] = stop["lng"]
                else:
                    leg["to_lat"] = dlat; leg["to_lng"] = dlng

    def get_route_legs_public(self, source_lat: float, source_lng: float,
                               dest_lat: float, dest_lng: float,
                               budget: float = None, group_size: int = 1) -> list:
        direct_dist = self.haversine_distance(source_lat, source_lng, dest_lat, dest_lng)

        possible_routes = []
        possible_routes.extend(self._generate_bus_routes(source_lat, source_lng, dest_lat, dest_lng, direct_dist, group_size))
        possible_routes.extend(self._generate_metro_routes(source_lat, source_lng, dest_lat, dest_lng, direct_dist, group_size))
        possible_routes.extend(self._generate_metro_interchange_routes(source_lat, source_lng, dest_lat, dest_lng, direct_dist, group_size))
        possible_routes.extend(self._generate_kia_routes(source_lat, source_lng, dest_lat, dest_lng, direct_dist, group_size))
        possible_routes.extend(self._generate_multi_modal_routes(source_lat, source_lng, dest_lat, dest_lng, direct_dist, group_size))

        if budget:
            possible_routes = [r for r in possible_routes if r["total_fare"] <= budget]

        for r in possible_routes:
            score, expl = self._topsis_score(r, budget, group_size)
            r["overall_score"] = score
            r["score_explanation"] = expl
            self._add_leg_coords(r, source_lat, source_lng, dest_lat, dest_lng)

        possible_routes.sort(key=lambda x: (x["overall_score"], -x.get("total_fare", 999)), reverse=True)
        return possible_routes[:8]

    def _get_bus_route_nums(self, src_stop: dict, dest_stop: dict, max_routes: int = 3) -> list:
        common = self._find_common_routes(src_stop, dest_stop)
        return common[:max_routes]

    def _generate_bus_routes(self, slat, slng, dlat, dlng, dist, group_size):
        routes = []
        nearby_src_stops = db.find_nearby_bus_stops(slat, slng, 1.0)
        nearby_dest_stops = db.find_nearby_bus_stops(dlat, dlng, 1.0)

        if nearby_src_stops and nearby_dest_stops:
            src_stop = nearby_src_stops[0]
            dest_stop = nearby_dest_stops[0]
            walking_to_stop = self.haversine_distance(slat, slng, src_stop["lat"], src_stop["lng"])
            walking_from_stop = self.haversine_distance(dlat, dlng, dest_stop["lat"], dest_stop["lng"])
            bus_dist = self.haversine_distance(src_stop["lat"], src_stop["lng"], dest_stop["lat"], dest_stop["lng"])
            bus_fare = db.get_bmtc_ordinary_fare(bus_dist) * group_size
            total_walk = walking_to_stop + walking_from_stop
            common_routes = self._get_bus_route_nums(src_stop, dest_stop)
            route_str = ", ".join(common_routes) if common_routes else "Multiple routes available"

            routes.append({
                "type": "bus_ordinary",
                "total_fare": bus_fare,
                "total_duration_minutes": (bus_dist / 25) * 60 + total_walk * 12,
                "total_distance_km": round(bus_dist + total_walk, 2),
                "total_walking_km": round(total_walk, 2),
                "overall_score": 80 - (bus_dist * 0.5) + (group_size == 1) * 10,
                "route_numbers": common_routes,
                "legs": [
                    {
                        "from": "Your Location", "to": src_stop["name"],
                        "mode": "walk",
                        "distance_km": round(walking_to_stop, 2),
                        "duration_minutes": round(walking_to_stop * 12),
                        "fare": 0
                    },
                    {
                        "from": src_stop["name"], "to": dest_stop["name"],
                        "mode": "bus_ordinary",
                        "distance_km": round(bus_dist, 2),
                        "duration_minutes": round((bus_dist / 25) * 60),
                        "fare": bus_fare,
                        "route_numbers": common_routes,
                        "instructions": f"Board bus {route_str} from {src_stop['name']}"
                    },
                    {
                        "from": dest_stop["name"], "to": "Your Destination",
                        "mode": "walk",
                        "distance_km": round(walking_from_stop, 2),
                        "duration_minutes": round(walking_from_stop * 12),
                        "fare": 0
                    }
                ]
            })

            ac_fare = db.get_bmtc_ac_fare(bus_dist) * group_size
            routes.append({
                "type": "bus_ac_vajra",
                "total_fare": ac_fare,
                "total_duration_minutes": (bus_dist / 30) * 60 + total_walk * 12,
                "total_distance_km": round(bus_dist + total_walk, 2),
                "total_walking_km": round(total_walk, 2),
                "overall_score": 75 - (bus_dist * 0.4) + (group_size == 1) * 10,
                "route_numbers": common_routes,
                "legs": [
                    {
                        "from": "Your Location", "to": src_stop["name"],
                        "mode": "walk",
                        "distance_km": round(walking_to_stop, 2),
                        "duration_minutes": round(walking_to_stop * 12),
                        "fare": 0
                    },
                    {
                        "from": src_stop["name"], "to": dest_stop["name"],
                        "mode": "bus_ac_vajra",
                        "distance_km": round(bus_dist, 2),
                        "duration_minutes": round((bus_dist / 30) * 60),
                        "fare": ac_fare,
                        "route_numbers": common_routes,
                        "instructions": f"Board AC bus {route_str} from {src_stop['name']}"
                    },
                    {
                        "from": dest_stop["name"], "to": "Your Destination",
                        "mode": "walk",
                        "distance_km": round(walking_from_stop, 2),
                        "duration_minutes": round(walking_from_stop * 12),
                        "fare": 0
                    }
                ]
            })
        return routes

    def _generate_metro_routes(self, slat, slng, dlat, dlng, dist, group_size):
        routes = []
        nearby_src = db.find_nearby_metro_stations(slat, slng, 2.0)
        nearby_dest = db.find_nearby_metro_stations(dlat, dlng, 2.0)

        if nearby_src and nearby_dest:
            src_metro = nearby_src[0]
            dest_metro = nearby_dest[0]
            walking_to = self.haversine_distance(slat, slng, src_metro["lat"], src_metro["lng"])
            walking_from = self.haversine_distance(dlat, dlng, dest_metro["lat"], dest_metro["lng"])
            metro_dist = self.haversine_distance(src_metro["lat"], src_metro["lng"], dest_metro["lat"], dest_metro["lng"])
            metro_fare = db.get_metro_fare(metro_dist) * group_size
            total_walk = walking_to + walking_from
            same_line = src_metro.get("line") == dest_metro.get("line")

            routes.append({
                "type": "metro",
                "total_fare": metro_fare,
                "total_duration_minutes": round((metro_dist / 35) * 60 + total_walk * 12 + (5 if not same_line else 0)),
                "total_distance_km": round(metro_dist + total_walk, 2),
                "total_walking_km": round(total_walk, 2),
                "overall_score": 85 - (metro_dist * 0.3) + (10 if same_line else 0),
                "legs": [
                    {
                        "from": "Your Location", "to": src_metro["name"],
                        "mode": "walk",
                        "distance_km": round(walking_to, 2),
                        "duration_minutes": round(walking_to * 12),
                        "fare": 0
                    },
                    {
                        "from": src_metro["name"], "to": dest_metro["name"],
                        "mode": "metro",
                        "line": src_metro.get("line"),
                        "distance_km": round(metro_dist, 2),
                        "duration_minutes": round((metro_dist / 35) * 60),
                        "fare": metro_fare,
                        "instructions": f"Take {src_metro.get('line')} from {src_metro['name']} to {dest_metro['name']}"
                    },
                    {
                        "from": dest_metro["name"], "to": "Your Destination",
                        "mode": "walk",
                        "distance_km": round(walking_from, 2),
                        "duration_minutes": round(walking_from * 12),
                        "fare": 0
                    }
                ]
            })
        return routes

    def _generate_metro_interchange_routes(self, slat, slng, dlat, dlng, dist, group_size):
        routes = []
        nearby_src = db.find_nearby_metro_stations(slat, slng, 2.0)
        nearby_dest = db.find_nearby_metro_stations(dlat, dlng, 2.0)

        if not nearby_src or not nearby_dest:
            return routes

        src_metro = nearby_src[0]
        dest_metro = nearby_dest[0]

        if src_metro.get("line") == dest_metro.get("line"):
            return routes

        interchanges = [s for s in db.metro_stations if s.get("is_interchange") and s.get("line") in (src_metro.get("line"), dest_metro.get("line"))]
        if not interchanges:
            return routes

        for ic in interchanges:
            if ic.get("line") != src_metro.get("line"):
                continue
            walking_to = self.haversine_distance(slat, slng, src_metro["lat"], src_metro["lng"])
            leg1_dist = db.get_metro_distance_between(src_metro["name"], ic["name"]) or self.haversine_distance(src_metro["lat"], src_metro["lng"], ic["lat"], ic["lng"])
            leg2_dist = db.get_metro_distance_between(ic["name"], dest_metro["name"]) or self.haversine_distance(ic["lat"], ic["lng"], dest_metro["lat"], dest_metro["lng"])
            walking_from = self.haversine_distance(dlat, dlng, dest_metro["lat"], dest_metro["lng"])
            total_metro_dist = leg1_dist + leg2_dist
            metro_fare = db.get_metro_fare(total_metro_dist) * group_size
            total_walk = walking_to + walking_from

            dest_line_stations = [s for s in db.metro_stations if s.get("line") == dest_metro.get("line")]
            dest_ic = None
            for s in dest_line_stations:
                if s.get("is_interchange"):
                    sn = s["name"].lower()
                    icn = ic["name"].lower()
                    if sn == icn or sn in icn or icn in sn:
                        dest_ic = s
                        break

            if not dest_ic:
                continue

            routes.append({
                "type": "metro_interchange",
                "total_fare": metro_fare,
                "total_duration_minutes": round((leg1_dist / 35) * 60 + (leg2_dist / 35) * 60 + total_walk * 12 + 10),
                "total_distance_km": round(total_metro_dist + total_walk, 2),
                "total_walking_km": round(total_walk, 2),
                "overall_score": 82 - (total_metro_dist * 0.2),
                "legs": [
                    {
                        "from": "Your Location", "to": src_metro["name"],
                        "mode": "walk",
                        "distance_km": round(walking_to, 2),
                        "duration_minutes": round(walking_to * 12),
                        "fare": 0
                    },
                    {
                        "from": src_metro["name"], "to": ic["name"],
                        "mode": "metro",
                        "line": src_metro.get("line"),
                        "distance_km": round(leg1_dist, 2),
                        "duration_minutes": round((leg1_dist / 35) * 60),
                        "fare": round(metro_fare * 0.5, 2),
                        "instructions": f"Take {src_metro.get('line')} from {src_metro['name']} to {ic['name']} (interchange)"
                    },
                    {
                        "from": ic["name"], "to": dest_metro["name"],
                        "mode": "metro",
                        "line": dest_metro.get("line"),
                        "distance_km": round(leg2_dist, 2),
                        "duration_minutes": round((leg2_dist / 35) * 60),
                        "fare": round(metro_fare * 0.5, 2),
                        "instructions": f"Switch to {dest_metro.get('line')} at {ic['name']} to {dest_metro['name']}"
                    },
                    {
                        "from": dest_metro["name"], "to": "Your Destination",
                        "mode": "walk",
                        "distance_km": round(walking_from, 2),
                        "duration_minutes": round(walking_from * 12),
                        "fare": 0
                    }
                ]
            })
        return routes[:2]

    def _generate_kia_routes(self, slat, slng, dlat, dlng, dist, group_size):
        routes = []
        if not db.kia_routes:
            return routes
        nearby_src_stops = db.find_nearby_bus_stops(slat, slng, 2.0)
        nearby_dest_stops = db.find_nearby_bus_stops(dlat, dlng, 2.0)
        if not nearby_src_stops or not nearby_dest_stops:
            return routes
        src_stop = nearby_src_stops[0]
        dest_stop = nearby_dest_stops[0]
        src_stop_name = src_stop["name"].lower()
        dest_stop_name = dest_stop["name"].lower()
        for route_id, route_data in db.kia_routes.items():
            stops = route_data.get("stops", [])
            src_idx = None
            dest_idx = None
            for i, s in enumerate(stops):
                sn = s["stop_name"].lower()
                if src_stop_name in sn or sn in src_stop_name:
                    src_idx = i
                if dest_stop_name in sn or sn in dest_stop_name:
                    dest_idx = i
            if src_idx is not None and dest_idx is not None and src_idx < dest_idx:
                src_s = stops[src_idx]
                dest_s = stops[dest_idx]
                kia_fare = dest_s.get("fare", 0) - src_s.get("fare", 0)
                if kia_fare <= 0 and dest_s.get("fare", 0) > 0:
                    kia_fare = dest_s.get("fare", 210)
                walking_to = 0
                walking_from = 0
                kia_dist = dist * 0.8
                routes.append({
                    "type": "kia_bus",
                    "total_fare": max(kia_fare, 50) * group_size,
                    "total_duration_minutes": round((kia_dist / 40) * 60 + (walking_to + walking_from) * 12),
                    "total_distance_km": round(kia_dist + walking_to + walking_from, 2),
                    "total_walking_km": round(walking_to + walking_from, 2),
                    "overall_score": 82,
                    "route_id": route_id,
                    "route_info": route_data.get("route_info", ""),
                    "legs": [
                        {"from": "Your Location", "to": src_s["stop_name"], "mode": "walk",
                         "distance_km": round(walking_to, 2), "duration_minutes": round(walking_to * 12), "fare": 0},
                        {"from": src_s["stop_name"], "to": dest_s["stop_name"], "mode": "bus_ac_vajra",
                         "distance_km": round(kia_dist, 2), "duration_minutes": round((kia_dist / 40) * 60),
                         "fare": max(kia_fare, 50) * group_size, "line": route_id, "instructions": f"Board {route_id}: {route_data.get('route_info', '')}"},
                        {"from": dest_s["stop_name"], "to": "Your Destination", "mode": "walk",
                         "distance_km": round(walking_from, 2), "duration_minutes": round(walking_from * 12), "fare": 0}
                    ]
                })
        return routes[:2]

    def _generate_multi_modal_routes(self, slat, slng, dlat, dlng, dist, group_size):
        routes = []
        bus_stops = db.find_nearby_bus_stops(slat, slng, 1.0)
        metro_stations = db.find_nearby_metro_stations(slat, slng, 2.0)
        dest_bus_stops = db.find_nearby_bus_stops(dlat, dlng, 1.0)
        dest_metro = db.find_nearby_metro_stations(dlat, dlng, 2.0)

        # Bus -> Metro
        if bus_stops and dest_metro:
            for src_bus in bus_stops[:2]:
                for dst_m in dest_metro[:2]:
                    walking_to_bus = self.haversine_distance(slat, slng, src_bus["lat"], src_bus["lng"])
                    bus_dist = self.haversine_distance(src_bus["lat"], src_bus["lng"], dst_m["lat"], dst_m["lng"])
                    metro_near_src = None
                    for m in metro_stations:
                        d = self.haversine_distance(src_bus["lat"], src_bus["lng"], m["lat"], m["lng"])
                        if d < 2.0:
                            metro_near_src = m
                            break
                    if metro_near_src:
                        metro_dist_via = db.get_metro_distance_between(metro_near_src["name"], dst_m["name"]) or bus_dist * 0.7
                        metro_from_name = metro_near_src["name"]
                    else:
                        metro_dist_via = bus_dist * 0.7
                        metro_from_name = dst_m["name"]
                    walking_from_metro = self.haversine_distance(dlat, dlng, dst_m["lat"], dst_m["lng"])
                    bus_fare = db.get_bmtc_ordinary_fare(bus_dist)
                    metro_fare = db.get_metro_fare(metro_dist_via) * group_size
                    total_walk = walking_to_bus + walking_from_metro
                    total_dur = (bus_dist / 25) * 60 + (metro_dist_via / 35) * 60 + total_walk * 12 + 5
                    common_routes = self._get_bus_route_nums(src_bus, dst_m) if not metro_near_src else self._get_bus_route_nums(src_bus, {})
                    route_str = ", ".join(common_routes[:2]) if common_routes else "Multiple"
                    routes.append({
                        "type": "bus_to_metro",
                        "total_fare": round(bus_fare + metro_fare, 2),
                        "total_duration_minutes": round(total_dur),
                        "total_distance_km": round(bus_dist + metro_dist_via + total_walk, 2),
                        "total_walking_km": round(total_walk, 2),
                        "overall_score": 75,
                        "legs": [
                            {"from": "Your Location", "to": src_bus["name"], "mode": "walk",
                             "distance_km": round(walking_to_bus, 2), "duration_minutes": round(walking_to_bus * 12), "fare": 0},
                            {"from": src_bus["name"], "to": dst_m["name"], "mode": "bus_ordinary",
                             "distance_km": round(bus_dist, 2), "duration_minutes": round(bus_dist / 25 * 60),
                             "fare": round(bus_fare * group_size, 2), "route_numbers": common_routes,
                             "instructions": f"Bus {route_str} to {dst_m['name']}"},
                            {"from": metro_from_name, "to": dst_m["name"], "mode": "metro", "line": dst_m.get("line"),
                             "distance_km": round(metro_dist_via, 2), "duration_minutes": round(metro_dist_via / 35 * 60), "fare": metro_fare},
                            {"from": dst_m["name"], "to": "Your Destination", "mode": "walk",
                             "distance_km": round(walking_from_metro, 2), "duration_minutes": round(walking_from_metro * 12), "fare": 0}
                        ]
                    })

        # Metro -> Bus
        if metro_stations and dest_bus_stops:
            for src_m in metro_stations[:2]:
                for dst_bus in dest_bus_stops[:2]:
                    walking_to_metro = self.haversine_distance(slat, slng, src_m["lat"], src_m["lng"])
                    metro_near_dest = None
                    for m in dest_metro:
                        d = self.haversine_distance(dst_bus["lat"], dst_bus["lng"], m["lat"], m["lng"])
                        if d < 2.0:
                            metro_near_dest = m
                            break
                    if metro_near_dest:
                        metro_dist_via = db.get_metro_distance_between(src_m["name"], metro_near_dest["name"]) or dist * 0.5
                        metro_to_name = metro_near_dest["name"]
                    else:
                        metro_dist_via = dist * 0.5
                        metro_to_name = src_m["name"]
                    bus_from_metro = self.haversine_distance(src_m["lat"], src_m["lng"], dst_bus["lat"], dst_bus["lng"])
                    walking_from_bus = self.haversine_distance(dlat, dlng, dst_bus["lat"], dst_bus["lng"])
                    metro_fare = db.get_metro_fare(abs(src_m.get("sequence", 0) - dst_bus.get("sequence", 0)) * 1.5) if metro_stations else db.get_metro_fare(dist)
                    if metro_fare < 11:
                        metro_fare = db.get_metro_fare(dist * 0.6)
                    bus_fare = db.get_bmtc_ordinary_fare(bus_from_metro)
                    total_walk = walking_to_metro + walking_from_bus
                    total_dur = (metro_dist_via / 35) * 60 + (bus_from_metro / 25) * 60 + total_walk * 12 + 5
                    common_routes = self._get_bus_route_nums(dst_bus, {})
                    route_str = ", ".join(common_routes[:2]) if common_routes else "Multiple"
                    routes.append({
                        "type": "metro_to_bus",
                        "total_fare": round(metro_fare * group_size + bus_fare * group_size, 2),
                        "total_duration_minutes": round(total_dur),
                        "total_distance_km": round(metro_dist_via + bus_from_metro + total_walk, 2),
                        "total_walking_km": round(total_walk, 2),
                        "overall_score": 73,
                        "legs": [
                            {"from": "Your Location", "to": src_m["name"], "mode": "walk",
                             "distance_km": round(walking_to_metro, 2), "duration_minutes": round(walking_to_metro * 12), "fare": 0},
                            {"from": src_m["name"], "to": metro_to_name, "mode": "metro", "line": src_m.get("line"),
                             "distance_km": round(metro_dist_via, 2), "duration_minutes": round(metro_dist_via / 35 * 60), "fare": round(metro_fare * group_size, 2)},
                            {"from": src_m["name"], "to": dst_bus["name"], "mode": "bus_ordinary",
                             "distance_km": round(bus_from_metro, 2), "duration_minutes": round(bus_from_metro / 25 * 60),
                             "fare": round(bus_fare * group_size, 2), "route_numbers": common_routes,
                             "instructions": f"Bus {route_str} to {dst_bus['name']}"},
                            {"from": dst_bus["name"], "to": "Your Destination", "mode": "walk",
                             "distance_km": round(walking_from_bus, 2), "duration_minutes": round(walking_from_bus * 12), "fare": 0}
                        ]
                    })
        return routes[:3]

    def get_mini_path_options(self, source_lat: float, source_lng: float,
                               dest_lat: float, dest_lng: float,
                               group_size: int = 1) -> dict:
        direct_dist = _safe(self.haversine_distance(source_lat, source_lng, dest_lat, dest_lng))
        nearby_bus = db.find_nearby_bus_stops(source_lat, source_lng, 1.0) or []
        nearby_metro = db.find_nearby_metro_stations(source_lat, source_lng, 2.0) or []

        walking_options = []
        if 0 < direct_dist <= 5:
            walk_time = direct_dist * 12
            walking_options.append({
                "mode": "walk",
                "from": "Your Location",
                "to": "Destination",
                "distance_km": round(_safe(direct_dist), 2),
                "duration_minutes": round(_safe(walk_time)),
                "fare": 0,
                "instructions": f"Walk {direct_dist:.1f}km to destination",
                "from_lat": source_lat, "from_lng": source_lng,
                "to_lat": dest_lat, "to_lng": dest_lng,
            })

        bus_options = []
        for stop in nearby_bus[:3]:
            dist = _safe(self.haversine_distance(source_lat, source_lng, stop["lat"], stop["lng"]))
            stop_name = stop.get("name", "Bus Stop")
            bus_options.append({
                "mode": "walk_to_bus",
                "from": "Your Location",
                "to": stop_name,
                "distance_km": round(dist, 2),
                "duration_minutes": round(dist * 12),
                "fare": 0,
                "stop_name": stop_name,
                "stop_lat": _safe(stop.get("lat")),
                "stop_lng": _safe(stop.get("lng")),
                "from_lat": source_lat, "from_lng": source_lng,
                "to_lat": _safe(stop.get("lat")), "to_lng": _safe(stop.get("lng")),
            })

        metro_options = []
        for station in nearby_metro[:3]:
            dist = _safe(self.haversine_distance(source_lat, source_lng, station["lat"], station["lng"]))
            station_name = station.get("name", "Metro Station")
            metro_options.append({
                "mode": "walk_to_metro",
                "from": "Your Location",
                "to": station_name,
                "distance_km": round(dist, 2),
                "duration_minutes": round(dist * 12),
                "fare": 0,
                "station_name": station_name,
                "station_lat": _safe(station.get("lat")),
                "station_lng": _safe(station.get("lng")),
                "from_lat": source_lat, "from_lng": source_lng,
                "to_lat": _safe(station.get("lat")), "to_lng": _safe(station.get("lng")),
            })

        dest_bus = db.find_nearby_bus_stops(dest_lat, dest_lng, 1.0) or []
        dest_metro = db.find_nearby_metro_stations(dest_lat, dest_lng, 2.0) or []

        dest_bus_options = []
        for stop in dest_bus[:3]:
            dist = _safe(self.haversine_distance(dest_lat, dest_lng, stop["lat"], stop["lng"]))
            stop_name = stop.get("name", "Bus Stop")
            dest_bus_options.append({
                "mode": "walk_from_bus",
                "from": stop_name,
                "to": "Destination",
                "distance_km": round(dist, 2),
                "duration_minutes": round(dist * 12),
                "fare": 0,
                "stop_name": stop_name,
                "stop_lat": _safe(stop.get("lat")),
                "stop_lng": _safe(stop.get("lng")),
                "from_lat": _safe(stop.get("lat")), "from_lng": _safe(stop.get("lng")),
                "to_lat": dest_lat, "to_lng": dest_lng,
            })

        dest_metro_options = []
        for station in dest_metro[:3]:
            dist = _safe(self.haversine_distance(dest_lat, dest_lng, station["lat"], station["lng"]))
            station_name = station.get("name", "Metro Station")
            dest_metro_options.append({
                "mode": "walk_from_metro",
                "from": station_name,
                "to": "Destination",
                "distance_km": round(dist, 2),
                "duration_minutes": round(dist * 12),
                "fare": 0,
                "station_name": station_name,
                "station_lat": _safe(station.get("lat")),
                "station_lng": _safe(station.get("lng")),
                "from_lat": _safe(station.get("lat")), "from_lng": _safe(station.get("lng")),
                "to_lat": dest_lat, "to_lng": dest_lng,
            })

        # Transit ride options (bus/metro between nearby stops)
        transit_ride_options = {"bus": [], "metro": []}
        for src_stop in nearby_bus[:2]:
            for dst_stop in dest_bus[:2]:
                transit_dist = _safe(self.haversine_distance(src_stop["lat"], src_stop["lng"], dst_stop["lat"], dst_stop["lng"]))
                if transit_dist < 0.5:
                    continue
                bus_fare_pp = db.get_bmtc_ordinary_fare(transit_dist) or 10
                bus_fare_pp = max(10, round(bus_fare_pp))
                transit_ride_options["bus"].append({
                    "mode": "bus",
                    "from": src_stop.get("name", "Bus Stop"),
                    "to": dst_stop.get("name", "Bus Stop"),
                    "distance_km": round(_safe(transit_dist), 2),
                    "duration_minutes": round(transit_dist * 4),
                    "fare": bus_fare_pp * group_size,
                    "per_person": bus_fare_pp,
                    "from_lat": _safe(src_stop.get("lat")), "from_lng": _safe(src_stop.get("lng")),
                    "to_lat": _safe(dst_stop.get("lat")), "to_lng": _safe(dst_stop.get("lng")),
                    "instructions": f"Bus ~₹{bus_fare_pp * group_size} (₹{bus_fare_pp}/person)",
                })
        for src_station in nearby_metro[:2]:
            for dst_station in dest_metro[:2]:
                transit_dist = _safe(self.haversine_distance(src_station["lat"], src_station["lng"], dst_station["lat"], dst_station["lng"]))
                if transit_dist < 0.5:
                    continue
                metro_fare_pp = round(db.get_metro_fare(transit_dist) or 15)
                transit_ride_options["metro"].append({
                    "mode": "metro",
                    "from": src_station.get("name", "Metro Station"),
                    "to": dst_station.get("name", "Metro Station"),
                    "distance_km": round(_safe(transit_dist), 2),
                    "duration_minutes": round(transit_dist * 2),
                    "fare": metro_fare_pp * group_size,
                    "per_person": metro_fare_pp,
                    "from_lat": _safe(src_station.get("lat")), "from_lng": _safe(src_station.get("lng")),
                    "to_lat": _safe(dst_station.get("lat")), "to_lng": _safe(dst_station.get("lng")),
                    "instructions": f"Metro ~₹{metro_fare_pp * group_size} (₹{metro_fare_pp}/person)",
                })

        # Add direct ride options (filtered by group capacity)
        ride_options = []
        ride_types = [
            ("cab", "Uber Go / Ola Mini", 14, 3, 25, "🚕", 4),
            ("cab_xl", "Uber XL / Ola XL", 20, 3, 40, "🚐", 6),
            ("auto", "Auto", 10, 5, 15, "🛺", 3),
            ("bike", "Uber Moto / Rapido", 6, 2, 10, "🏍️", 1),
            ("cab_women", "Uber for Women / Ola for Women", 14, 3, 25, "👩", 4),
            ("cab_pet", "Uber Pet", 17, 3, 30, "🐾", 4),
        ]
        for mode, label, per_km_rate, time_per_km, base_fare, icon, capacity in ride_types:
            if group_size > capacity:
                continue
            pp = round(base_fare + direct_dist * per_km_rate)
            total = pp * group_size
            ride_options.append({
                "mode": mode,
                "label": label,
                "icon": icon,
                "from": "Your Location", "to": "Destination",
                "distance_km": round(_safe(direct_dist), 2),
                "duration_minutes": round(direct_dist * time_per_km),
                "fare": total,
                "per_person": pp,
                "group_capacity": capacity,
                "instructions": f"{label} ~₹{total} (₹{pp}/person, seats {capacity})",
                "from_lat": source_lat, "from_lng": source_lng,
                "to_lat": dest_lat, "to_lng": dest_lng,
            })



        return {
            "source_walk_options": walking_options,
            "direct_ride_options": ride_options,
            "source_to_transit": {"bus": bus_options, "metro": metro_options},
            "transit_ride_options": transit_ride_options,
            "transit_to_dest": {"bus": dest_bus_options, "metro": dest_metro_options},
            "direct_distance_km": round(_safe(direct_dist), 2),
            "source_lat": source_lat, "source_lng": source_lng,
            "dest_lat": dest_lat, "dest_lng": dest_lng,
        }

    def _is_outside_bengaluru(self, lat: float, lng: float, threshold_km: float = 35.0) -> bool:
        center = (12.9716, 77.5946)
        dist = self.haversine_distance(center[0], center[1], lat, lng)
        return dist > threshold_km

    def _find_farthest_bus_stop_toward_dest(self, from_lat: float, from_lng: float,
                                             dest_lat: float, dest_lng: float) -> dict | None:
        stops = list(db.bus_stops.values())
        if not stops:
            return None
        dest_dist = {}
        for s in stops:
            d = self.haversine_distance(s["lat"], s["lng"], dest_lat, dest_lng)
            dest_dist[s["stop_id"]] = d
        sorted_stops = sorted(stops, key=lambda s: dest_dist.get(s["stop_id"], 999))
        top3 = sorted_stops[:3]
        farthest_from_center = None
        max_center_dist = 0
        center = (12.9716, 77.5946)
        for s in top3:
            cd = self.haversine_distance(center[0], center[1], s["lat"], s["lng"])
            if cd > max_center_dist:
                max_center_dist = cd
                farthest_from_center = s
        return farthest_from_center

    def get_segment_step_options(self, from_lat: float, from_lng: float, from_name: str,
                                  dest_lat: float, dest_lng: float, dest_name: str,
                                  group_size: int = 1, budget: float = None) -> dict:
        """Return all possible next steps from a location toward destination."""
        from_dist = _safe(self.haversine_distance(from_lat, from_lng, dest_lat, dest_lng))

        # --- Direct to destination (walk + rides) ---
        direct_options = []
        # Walk: show for distances up to 5km
        if 0 < from_dist <= 5:
            direct_options.append({
                "mode": "walk", "label": "Walk", "icon": "🚶",
                "from": from_name, "to": dest_name,
                "distance_km": round(_safe(from_dist), 2),
                "duration_minutes": round(from_dist * 12),
                "fare": 0, "per_person": 0,
                "from_lat": from_lat, "from_lng": from_lng,
                "to_lat": dest_lat, "to_lng": dest_lng,
                "path": self._interpolate_path(from_lat, from_lng, dest_lat, dest_lng, 6),
            })

        ride_types = [
            ("cab", "Uber Go / Ola Mini", 14, 3, 25, "🚕", 4),
            ("cab_xl", "Uber XL / Ola XL", 20, 3, 40, "🚐", 6),
            ("auto", "Auto", 10, 5, 15, "🛺", 3),
            ("bike", "Uber Moto / Rapido", 6, 2, 10, "🏍️", 1),
        ]

        # Smart distance filtering for rides:
        # - < 1km: only walk (no rides needed)
        # - 1-2km: bike and walk only
        # - > 2km: all ride options
        if from_dist >= 1.0:
            for mode, label, per_km_rate, time_per_km, base_fare, icon, capacity in ride_types:
                if group_size > capacity:
                    continue
                # For 1-2km distance, only show bike
                if 1.0 <= from_dist < 2.0 and mode not in ("bike",):
                    continue
                pp = round(base_fare + from_dist * per_km_rate)
                total = pp * group_size
                if budget and total > budget:
                    continue
                direct_options.append({
                    "mode": mode, "label": label, "icon": icon,
                    "from": from_name, "to": dest_name,
                    "distance_km": round(_safe(from_dist), 2),
                    "duration_minutes": round(from_dist * time_per_km),
                    "fare": total, "per_person": pp, "group_capacity": capacity,
                    "from_lat": from_lat, "from_lng": from_lng,
                    "to_lat": dest_lat, "to_lng": dest_lng,
                    "path": self._interpolate_path(from_lat, from_lng, dest_lat, dest_lng, 6),
                })

        # --- Via transit stops ---
        via_stops = []
        nearby_bus = db.find_nearby_bus_stops(from_lat, from_lng, 2.0) or []
        nearby_metro = db.find_nearby_metro_stations(from_lat, from_lng, 3.0) or []

        # Out-of-Bengaluru: BMTC max + cab combo (as a via segment, not direct)
        if self._is_outside_bengaluru(dest_lat, dest_lng) and nearby_bus:
            farthest_stop = self._find_farthest_bus_stop_toward_dest(from_lat, from_lng, dest_lat, dest_lng)
            if farthest_stop:
                bus_to_stop = _safe(self.haversine_distance(from_lat, from_lng, farthest_stop["lat"], farthest_stop["lng"]))
                stop_to_dest = _safe(self.haversine_distance(farthest_stop["lat"], farthest_stop["lng"], dest_lat, dest_lng))
                bus_fare = round(db.get_bmtc_ordinary_fare(bus_to_stop) or 6) * group_size
                cab_fare_pp = round(25 + stop_to_dest * 14)
                cab_total = cab_fare_pp * group_size
                total_fare = bus_fare + cab_total
                # Try to find common routes from any nearby bus stop to the farthest stop
                common_routes = []
                for bs in nearby_bus[:5]:
                    cr = self._get_bus_route_nums(bs, farthest_stop)
                    if cr:
                        common_routes = cr
                        break
                if not common_routes:
                    common_routes = farthest_stop.get("routes", [])[:3]
                via_stops.append({
                    "stop": {"name": farthest_stop["name"], "lat": _safe(farthest_stop.get("lat")), "lng": _safe(farthest_stop.get("lng")), "type": "bus"},
                    "reach_options": [{
                        "mode": "bus_ordinary", "label": f"Bus to {farthest_stop['name']} [{', '.join(common_routes[:3])}]", "icon": "🚌",
                        "from": from_name, "to": farthest_stop["name"],
                        "distance_km": round(bus_to_stop, 2),
                        "duration_minutes": round(bus_to_stop * 4),
                        "fare": bus_fare, "per_person": round(bus_fare / group_size),
                        "from_lat": from_lat, "from_lng": from_lng,
                        "to_lat": _safe(farthest_stop.get("lat")), "to_lng": _safe(farthest_stop.get("lng")),
                        "route_numbers": common_routes[:3],
                    }],
                    "from_stop_options": [{
                        "mode": "cab", "label": "Uber Go / Ola Mini", "icon": "🚕",
                        "from": farthest_stop["name"], "to": dest_name,
                        "distance_km": round(stop_to_dest, 2),
                        "duration_minutes": round(stop_to_dest * 3),
                        "fare": cab_total, "per_person": cab_fare_pp,
                        "from_lat": _safe(farthest_stop.get("lat")), "from_lng": _safe(farthest_stop.get("lng")),
                        "to_lat": dest_lat, "to_lng": dest_lng,
                        "arrives_at_stop": False,
                    }]
                })

        dest_nearby_bus = db.find_nearby_bus_stops(dest_lat, dest_lng, 1.0) or []
        dest_nearby_metro = db.find_nearby_metro_stations(dest_lat, dest_lng, 2.0) or []
        stop_to_dest_cutoff = max(2.0, self.haversine_distance(from_lat, from_lng, dest_lat, dest_lng) * 0.8)

        for stop in nearby_bus[:4]:
            stop_name = stop.get("name", "Bus Stop")
            dist = _safe(self.haversine_distance(from_lat, from_lng, stop["lat"], stop["lng"]))
            stop_to_dest_dist = _safe(self.haversine_distance(stop["lat"], stop["lng"], dest_lat, dest_lng))
            # Check if GTFS has data for this stop
            has_gtfs = _has_gtfs_route(stop_name)
            # Get all bus routes at this stop from GTFS
            all_routes = _gtfs_buses_at_stop(stop_name) if has_gtfs else []
            # Skip if no GTFS data and too far to walk AND no cabs would help
            if dist > 2 and not all_routes and stop_to_dest_dist > 10:
                continue
            # Only show if there's some transport connection possible
            if not all_routes and dist > 3:
                continue
            stop_entry = {
                "stop": {"name": stop_name, "lat": _safe(stop.get("lat")), "lng": _safe(stop.get("lng")), "type": "bus"},
                "reach_options": [],
                "from_stop_options": [],
            }
            # Walk to stop (only if within walkable distance)
            if dist <= 2:
                stop_entry["reach_options"].append({
                    "mode": "walk", "label": "Walk", "icon": "🚶",
                    "from": from_name, "to": stop_name,
                    "distance_km": round(dist, 2),
                    "duration_minutes": round(dist * 12),
                    "fare": 0, "per_person": 0,
                    "from_lat": from_lat, "from_lng": from_lng,
                    "to_lat": _safe(stop.get("lat")), "to_lng": _safe(stop.get("lng")),
                })
            # Ride to stop (only if walk is too far)
            if dist >= 1.0:
                for mode, label, per_km_rate, time_per_km, base_fare, icon, capacity in ride_types:
                    if group_size > capacity:
                        continue
                    # For 1-2km, only bike makes sense
                    if 1.0 <= dist < 2.0 and mode not in ("bike",):
                        continue
                    pp = round(base_fare + dist * per_km_rate)
                    total = pp * group_size
                    if budget and total > budget:
                        continue
                    stop_entry["reach_options"].append({
                        "mode": mode, "label": label, "icon": icon,
                        "from": from_name, "to": stop_name,
                        "distance_km": round(dist, 2),
                        "duration_minutes": round(dist * time_per_km),
                        "fare": total, "per_person": pp, "group_capacity": capacity,
                        "from_lat": from_lat, "from_lng": from_lng,
                        "to_lat": _safe(stop.get("lat")), "to_lng": _safe(stop.get("lng")),
                    })
            # From this stop: show all available bus routes with timings (individual route cards)
            if all_routes:
                for route_info in all_routes[:10]:
                    rn = route_info["route_number"]
                    next_deps = route_info["next_departures"]
                    transit_dist = stop_to_dest_dist * 0.6
                    bus_fare_pp = max(6, round(db.get_bmtc_ordinary_fare(transit_dist) or 6))
                    total_fare = bus_fare_pp * group_size
                    if budget and total_fare > budget:
                        continue
                    bus_times_list = [{"departure_time": t, "route": rn} for t in next_deps]
                    stop_entry["from_stop_options"].append({
                        "mode": "bus_ordinary", "label": f"Bus {rn}", "icon": "🚌",
                        "route_number": rn,
                        "from": stop_name, "to": f"{rn} towards destination",
                        "distance_km": round(_safe(transit_dist), 2),
                        "duration_minutes": round(transit_dist * 4),
                        "fare": total_fare, "per_person": bus_fare_pp,
                        "from_lat": _safe(stop.get("lat")), "from_lng": _safe(stop.get("lng")),
                        "to_lat": _safe(stop.get("lat")), "to_lng": _safe(stop.get("lng")),
                        "arrives_at_stop": True,
                        "bus_times": bus_times_list[:5],
                    })
                    # AC Vajra variant
                    ac_fare_pp = max(10, round(db.get_bmtc_ac_fare(transit_dist) or 10))
                    ac_total = ac_fare_pp * group_size
                    if not budget or ac_total <= budget:
                        stop_entry["from_stop_options"].append({
                            "mode": "bus_ac_vajra", "label": f"Bus {rn} AC", "icon": "🚌",
                            "route_number": rn,
                            "from": stop_name, "to": f"{rn} AC towards destination",
                            "distance_km": round(_safe(transit_dist), 2),
                            "duration_minutes": round(transit_dist * 3.5),
                            "fare": ac_total, "per_person": ac_fare_pp,
                            "from_lat": _safe(stop.get("lat")), "from_lng": _safe(stop.get("lng")),
                            "to_lat": _safe(stop.get("lat")), "to_lng": _safe(stop.get("lng")),
                            "arrives_at_stop": True,
                            "bus_times": bus_times_list[:5],
                        })
            # From this stop: metro rides (if dest has metro nearby)
            for dm in dest_nearby_metro[:2]:
                transit_dist = _safe(self.haversine_distance(stop["lat"], stop["lng"], dm["lat"], dm["lng"]))
                if transit_dist < 1.0:
                    continue
                metro_fare_pp = round(db.get_metro_fare(transit_dist) or 15)
                total_fare = metro_fare_pp * group_size
                if budget and total_fare > budget:
                    continue
                stop_entry["from_stop_options"].append({
                    "mode": "metro", "label": f"Metro to {dm['name']}", "icon": "🚇",
                    "from": stop_name, "to": dm.get("name", "Metro Station"),
                    "distance_km": round(_safe(transit_dist), 2),
                    "duration_minutes": round(transit_dist * 2),
                    "fare": total_fare, "per_person": metro_fare_pp,
                    "from_lat": _safe(stop.get("lat")), "from_lng": _safe(stop.get("lng")),
                    "to_lat": _safe(dm.get("lat")), "to_lng": _safe(dm.get("lng")),
                    "arrives_at_stop": True,
                })
            # From this stop: direct rides to destination
            if stop_to_dest_dist <= 2:
                stop_entry["from_stop_options"].append({
                    "mode": "walk", "label": "Walk to Destination", "icon": "🚶",
                    "from": stop_name, "to": dest_name,
                    "distance_km": round(_safe(stop_to_dest_dist), 2),
                    "duration_minutes": round(stop_to_dest_dist * 12),
                    "fare": 0, "per_person": 0,
                    "from_lat": _safe(stop.get("lat")), "from_lng": _safe(stop.get("lng")),
                    "to_lat": dest_lat, "to_lng": dest_lng,
                    "arrives_at_stop": False,
                })
            if stop_to_dest_dist >= 1.0:
                for mode, label, per_km_rate, time_per_km, base_fare, icon, capacity in ride_types:
                    if group_size > capacity:
                        continue
                    pp = round(base_fare + stop_to_dest_dist * per_km_rate)
                    total = pp * group_size
                    if budget and total > budget:
                        continue
                    stop_entry["from_stop_options"].append({
                        "mode": mode, "label": label + " to Destination", "icon": icon,
                        "from": stop_name, "to": dest_name,
                        "distance_km": round(_safe(stop_to_dest_dist), 2),
                        "duration_minutes": round(stop_to_dest_dist * time_per_km),
                        "fare": total, "per_person": pp,
                        "from_lat": _safe(stop.get("lat")), "from_lng": _safe(stop.get("lng")),
                        "to_lat": dest_lat, "to_lng": dest_lng,
                        "arrives_at_stop": False,
                    })
            via_stops.append(stop_entry)

        for station in nearby_metro[:3]:
            station_name = station.get("name", "Metro Station")
            dist = _safe(self.haversine_distance(from_lat, from_lng, station["lat"], station["lng"]))
            dest_metro = db.find_nearby_metro_stations(dest_lat, dest_lng, 2.0) or []
            # Skip if no dest metro nearby and no other meaningful connection
            if not dest_metro and dist > 2 and self._is_outside_bengaluru(dest_lat, dest_lng):
                continue
            stop_entry = {
                "stop": {"name": station_name, "lat": _safe(station.get("lat")), "lng": _safe(station.get("lng")), "type": "metro"},
                "reach_options": [],
                "from_stop_options": [],
            }
            if dist <= 2:
                stop_entry["reach_options"].append({
                    "mode": "walk", "label": "Walk", "icon": "🚶",
                    "from": from_name, "to": station_name,
                    "distance_km": round(dist, 2),
                    "duration_minutes": round(dist * 12),
                    "fare": 0, "per_person": 0,
                    "from_lat": from_lat, "from_lng": from_lng,
                    "to_lat": _safe(station.get("lat")), "to_lng": _safe(station.get("lng")),
                })
            if dist >= 0.5:
                for mode, label, per_km_rate, time_per_km, base_fare, icon, capacity in ride_types:
                    if group_size > capacity: continue
                    pp = round(base_fare + dist * per_km_rate)
                    total = pp * group_size
                    if budget and total > budget: continue
                    stop_entry["reach_options"].append({
                        "mode": mode, "label": label, "icon": icon,
                        "from": from_name, "to": station_name,
                        "distance_km": round(dist, 2),
                        "duration_minutes": round(dist * time_per_km),
                        "fare": total, "per_person": pp, "group_capacity": capacity,
                        "from_lat": from_lat, "from_lng": from_lng,
                        "to_lat": _safe(station.get("lat")), "to_lng": _safe(station.get("lng")),
                    })
            # Metro to dest metro station
            for dm in dest_metro[:2]:
                transit_dist = _safe(self.haversine_distance(station["lat"], station["lng"], dm["lat"], dm["lng"]))
                if transit_dist < 0.5: continue
                metro_fare_pp = round(db.get_metro_fare(transit_dist) or 15)
                total_fare = metro_fare_pp * group_size
                if budget and total_fare > budget: continue
                stop_entry["from_stop_options"].append({
                    "mode": "metro", "label": f"Metro to {dm['name']}", "icon": "🚇",
                    "from": station_name, "to": dm.get("name", "Metro Station"),
                    "distance_km": round(_safe(transit_dist), 2),
                    "duration_minutes": round(transit_dist * 2),
                    "fare": total_fare, "per_person": metro_fare_pp,
                    "from_lat": _safe(station.get("lat")), "from_lng": _safe(station.get("lng")),
                    "to_lat": _safe(dm.get("lat")), "to_lng": _safe(dm.get("lng")),
                    "arrives_at_stop": True,
                })
            # Bus from metro station — individual route cards using GTFS
            station_to_dest_dist = _safe(self.haversine_distance(station["lat"], station["lng"], dest_lat, dest_lng))
            metro_has_gtfs = _has_gtfs_route(station_name)
            metro_all_routes = _gtfs_buses_at_stop(station_name) if metro_has_gtfs else []
            if metro_all_routes:
                for route_info in metro_all_routes[:6]:
                    rn = route_info["route_number"]
                    next_deps = route_info["next_departures"]
                    transit_dist = station_to_dest_dist * 0.6
                    bus_fare_pp = max(6, round(db.get_bmtc_ordinary_fare(transit_dist) or 6))
                    total_fare = bus_fare_pp * group_size
                    if budget and total_fare > budget: continue
                    bus_times_list = [{"departure_time": t, "route": rn} for t in next_deps]
                    stop_entry["from_stop_options"].append({
                        "mode": "bus_ordinary", "label": f"Bus {rn}", "icon": "🚌",
                        "route_number": rn,
                        "from": station_name, "to": f"{rn} towards destination",
                        "distance_km": round(_safe(transit_dist), 2),
                        "duration_minutes": round(transit_dist * 4),
                        "fare": total_fare, "per_person": bus_fare_pp,
                        "from_lat": _safe(station.get("lat")), "from_lng": _safe(station.get("lng")),
                        "to_lat": _safe(station.get("lat")), "to_lng": _safe(station.get("lng")),
                        "arrives_at_stop": True,
                        "bus_times": bus_times_list[:5],
                    })
                    ac_fare_pp = max(10, round(db.get_bmtc_ac_fare(transit_dist) or 10))
                    ac_total = ac_fare_pp * group_size
                    if not budget or ac_total <= budget:
                        stop_entry["from_stop_options"].append({
                            "mode": "bus_ac_vajra", "label": f"Bus {rn} AC", "icon": "🚌",
                            "route_number": rn,
                            "from": station_name, "to": f"{rn} AC towards destination",
                            "distance_km": round(_safe(transit_dist), 2),
                            "duration_minutes": round(transit_dist * 3.5),
                            "fare": ac_total, "per_person": ac_fare_pp,
                            "from_lat": _safe(station.get("lat")), "from_lng": _safe(station.get("lng")),
                            "to_lat": _safe(station.get("lat")), "to_lng": _safe(station.get("lng")),
                            "arrives_at_stop": True,
                            "bus_times": bus_times_list[:5],
                        })
            # Direct rides from metro to destination
            if station_to_dest_dist <= 2:
                stop_entry["from_stop_options"].append({
                    "mode": "walk", "label": "Walk to Destination", "icon": "🚶",
                    "from": station_name, "to": dest_name,
                    "distance_km": round(_safe(station_to_dest_dist), 2),
                    "duration_minutes": round(station_to_dest_dist * 12),
                    "fare": 0, "per_person": 0,
                    "from_lat": _safe(station.get("lat")), "from_lng": _safe(station.get("lng")),
                    "to_lat": dest_lat, "to_lng": dest_lng,
                    "arrives_at_stop": False,
                })
            for mode, label, per_km_rate, time_per_km, base_fare, icon, capacity in ride_types:
                if group_size > capacity:
                    continue
                pp = round(base_fare + station_to_dest_dist * per_km_rate)
                total = pp * group_size
                if budget and total > budget:
                    continue
                stop_entry["from_stop_options"].append({
                    "mode": mode, "label": label + " to Destination", "icon": icon,
                    "from": station_name, "to": dest_name,
                    "distance_km": round(_safe(station_to_dest_dist), 2),
                    "duration_minutes": round(station_to_dest_dist * time_per_km),
                    "fare": total, "per_person": pp,
                    "from_lat": _safe(station.get("lat")), "from_lng": _safe(station.get("lng")),
                    "to_lat": dest_lat, "to_lng": dest_lng,
                    "arrives_at_stop": False,
                })
            via_stops.append(stop_entry)

        # Railway stations as via stops (for long-distance / out-of-Bengaluru)
        nearby_rail = db.find_nearby_railway_stations(from_lat, from_lng, 15.0) or []
        dest_rail = db.find_nearby_railway_stations(dest_lat, dest_lng, 30.0) or []
        if nearby_rail and (self._is_outside_bengaluru(dest_lat, dest_lng) or len(nearby_rail) > 0):
            for rail_stn in nearby_rail[:3]:
                rname = rail_stn.get("name", "Railway Station")
                rdist = _safe(self.haversine_distance(from_lat, from_lng, rail_stn["lat"], rail_stn["lng"]))
                stop_entry = {
                    "stop": {"name": rname, "lat": _safe(rail_stn.get("lat")), "lng": _safe(rail_stn.get("lng")), "type": "railway"},
                    "reach_options": [],
                    "from_stop_options": [],
                }
                if rdist <= 2:
                    stop_entry["reach_options"].append({
                        "mode": "walk", "label": "Walk", "icon": "🚶",
                        "from": from_name, "to": rname,
                        "distance_km": round(rdist, 2), "duration_minutes": round(rdist * 12),
                        "fare": 0, "per_person": 0,
                        "from_lat": from_lat, "from_lng": from_lng,
                        "to_lat": _safe(rail_stn.get("lat")), "to_lng": _safe(rail_stn.get("lng")),
                    })
                for mode, label, per_km_rate, time_per_km, base_fare, icon, capacity in ride_types:
                    if group_size > capacity: continue
                    pp = round(base_fare + rdist * per_km_rate)
                    total = pp * group_size
                    if budget and total > budget: continue
                    stop_entry["reach_options"].append({
                        "mode": mode, "label": label, "icon": icon,
                        "from": from_name, "to": rname,
                        "distance_km": round(rdist, 2), "duration_minutes": round(rdist * time_per_km),
                        "fare": total, "per_person": pp, "group_capacity": capacity,
                        "from_lat": from_lat, "from_lng": from_lng,
                        "to_lat": _safe(rail_stn.get("lat")), "to_lng": _safe(rail_stn.get("lng")),
                    })
                if dest_rail:
                    for dr in dest_rail[:2]:
                        train_dist = _safe(self.haversine_distance(rail_stn["lat"], rail_stn["lng"], dr["lat"], dr["lng"]))
                        if train_dist < 10: continue
                        train_fare_pp = max(15, round(train_dist * 0.8))
                        total_fare = train_fare_pp * group_size
                        if budget and total_fare > budget: continue
                        train_options = _get_train_options(rname, dr["name"])
                        for tn, tname, dep_time, arr_time in train_options[:3]:
                            dur = int((int(arr_time[:2])*60+int(arr_time[3:5])) - (int(dep_time[:2])*60+int(dep_time[3:5])))
                            if dur <= 0:
                                dur = round(train_dist * 1.2)
                            stop_entry["from_stop_options"].append({
                                "mode": "train", "label": f"Train {tn} {tname}", "icon": "🚆",
                                "from": rname, "to": dr["name"],
                                "distance_km": round(_safe(train_dist), 2),
                                "duration_minutes": dur,
                                "fare": total_fare, "per_person": train_fare_pp,
                                "from_lat": _safe(rail_stn.get("lat")), "from_lng": _safe(rail_stn.get("lng")),
                                "to_lat": _safe(dr.get("lat")), "to_lng": _safe(dr.get("lng")),
                                "arrives_at_stop": True,
                                "train_number": tn,
                                "departure_time": dep_time,
                                "arrival_time": arr_time,
                            })
                    # Last-mile cab from destination rail station to actual dest
                    for dr in dest_rail[:1]:
                        ddist = _safe(self.haversine_distance(dr["lat"], dr["lng"], dest_lat, dest_lng))
                        if ddist <= 2:
                            stop_entry["from_stop_options"].append({
                                "mode": "walk", "label": "Walk to Destination", "icon": "🚶",
                                "from": dr["name"], "to": dest_name,
                                "distance_km": round(ddist, 2),
                                "duration_minutes": round(ddist * 12),
                                "fare": 0, "per_person": 0,
                                "from_lat": _safe(dr.get("lat")), "from_lng": _safe(dr.get("lng")),
                                "to_lat": dest_lat, "to_lng": dest_lng,
                                "arrives_at_stop": False,
                            })
                        if ddist > 1:
                            for mode, label, per_km_rate, time_per_km, base_fare, icon, capacity in ride_types:
                                if group_size > capacity: continue
                                pp = round(base_fare + ddist * per_km_rate)
                                total = pp * group_size
                                if budget and total > budget: continue
                                stop_entry["from_stop_options"].append({
                                    "mode": mode, "label": label + " from " + dr["name"], "icon": icon,
                                    "from": dr["name"], "to": dest_name,
                                    "distance_km": round(ddist, 2),
                                    "duration_minutes": round(ddist * time_per_km),
                                    "fare": total, "per_person": pp,
                                    "from_lat": _safe(dr.get("lat")), "from_lng": _safe(dr.get("lng")),
                                    "to_lat": dest_lat, "to_lng": dest_lng,
                                    "arrives_at_stop": False,
                                })
                via_stops.append(stop_entry)

        # Add interpolated paths to all options for map display
        for opt in direct_options:
            if not opt.get("path") and opt.get("from_lat") and opt.get("to_lat"):
                opt["path"] = self._interpolate_path(opt["from_lat"], opt["from_lng"], opt["to_lat"], opt["to_lng"], 6)
        for vs in via_stops:
            for opt in vs.get("reach_options", []):
                if not opt.get("path") and opt.get("from_lat") and opt.get("to_lat"):
                    opt["path"] = self._interpolate_path(opt["from_lat"], opt["from_lng"], opt["to_lat"], opt["to_lng"], 6)
            for opt in vs.get("from_stop_options", []):
                if not opt.get("path") and opt.get("from_lat") and opt.get("to_lat"):
                    opt["path"] = self._interpolate_path(opt["from_lat"], opt["from_lng"], opt["to_lat"], opt["to_lng"], 6)

        # Filter via_stops: remove stops with no reach options AND no from_stop options
        via_stops = [vs for vs in via_stops
                     if (vs.get("reach_options") and len(vs["reach_options"]) > 0) or
                        (vs.get("from_stop_options") and len(vs["from_stop_options"]) > 0)]
        return {
            "from": {"lat": from_lat, "lng": from_lng, "name": from_name},
            "dest": {"lat": dest_lat, "lng": dest_lng, "name": dest_name},
            "direct_options": direct_options,
            "via_stops": via_stops,
        }

    def _add_direct_options(self, result: list, from_lat: float, from_lng: float, from_name: str,
                             dest_lat: float, dest_lng: float, dest_name: str,
                             group_size: int, budget: float):
        """Add direct options (walk/cab/auto/bike) from from to dest."""
        direct_dist = _safe(self.haversine_distance(from_lat, from_lng, dest_lat, dest_lng))
        ride_types = [
            ("cab", "Uber Go / Ola Mini", 14, 3, 25, "🚕", 4),
            ("cab_xl", "Uber XL / Ola XL", 20, 3, 40, "🚐", 6),
            ("auto", "Auto", 10, 5, 15, "🛺", 3),
            ("bike", "Uber Moto / Rapido", 6, 2, 10, "🏍️", 1),
        ]
        if direct_dist <= 5:
            result.append({
                "mode": "walk", "label": "Walk", "icon": "🚶",
                "from": from_name, "to": dest_name,
                "distance_km": round(direct_dist, 2), "duration_minutes": round(direct_dist * 12),
                "fare": 0, "per_person": 0,
                "from_lat": from_lat, "from_lng": from_lng,
                "to_lat": dest_lat, "to_lng": dest_lng,
                "arrives_at_stop": False,
            })
        # Smart distance filtering: <1km walk only, 1-2km only bike + walk
        if direct_dist >= 1.0:
            for mode, label, per_km, tpk, base, icon, cap in ride_types:
                if group_size > cap: continue
                if 1.0 <= direct_dist < 2.0 and mode not in ("bike",):
                    continue
                pp = round(base + direct_dist * per_km)
                total = pp * group_size
                if budget and total > budget: continue
                result.append({
                    "mode": mode, "label": label, "icon": icon,
                    "from": from_name, "to": dest_name,
                    "distance_km": round(direct_dist, 2), "duration_minutes": round(direct_dist * tpk),
                    "fare": total, "per_person": pp, "group_capacity": cap,
                    "from_lat": from_lat, "from_lng": from_lng,
                    "to_lat": dest_lat, "to_lng": dest_lng,
                    "arrives_at_stop": False,
                })

    def _add_reach_options(self, from_lat: float, from_lng: float, from_name: str,
                            stop_name: str, stop_lat: float, stop_lng: float, stop_type: str,
                            group_size: int, budget: float):
        """Build a single destination entry with reach options."""
        sdist = _safe(self.haversine_distance(from_lat, from_lng, stop_lat, stop_lng))
        ride_types = [
            ("cab", "Uber Go / Ola Mini", 14, 3, 25, "🚕", 4),
            ("cab_xl", "Uber XL / Ola XL", 20, 3, 40, "🚐", 6),
            ("auto", "Auto", 10, 5, 15, "🛺", 3),
            ("bike", "Uber Moto / Rapido", 6, 2, 10, "🏍️", 1),
        ]
        entry = {
            "stop": {"name": stop_name, "lat": _safe(stop_lat), "lng": _safe(stop_lng), "type": stop_type},
            "distance_from_current": round(sdist, 3),
            "reach_options": [],
            "transit_options": [],
        }
        if sdist <= 2:
            entry["reach_options"].append({
                "mode": "walk", "label": "Walk", "icon": "🚶",
                "from": from_name, "to": stop_name,
                "distance_km": round(sdist, 2), "duration_minutes": round(sdist * 12),
                "fare": 0, "per_person": 0,
                "from_lat": from_lat, "from_lng": from_lng,
                "to_lat": _safe(stop_lat), "to_lng": _safe(stop_lng),
                "arrives_at_stop": True,
            })
        if sdist >= 1.0:
            for mode, label, per_km, tpk, base, icon, cap in ride_types:
                if group_size > cap: continue
                if 1.0 <= sdist < 2.0 and mode not in ("bike",):
                    continue
                pp = round(base + sdist * per_km)
                total = pp * group_size
                if budget and total > budget: continue
                entry["reach_options"].append({
                    "mode": mode, "label": label, "icon": icon,
                    "from": from_name, "to": stop_name,
                    "distance_km": round(sdist, 2), "duration_minutes": round(sdist * tpk),
                    "fare": total, "per_person": pp, "group_capacity": cap,
                    "from_lat": from_lat, "from_lng": from_lng,
                    "to_lat": _safe(stop_lat), "to_lng": _safe(stop_lng),
                    "arrives_at_stop": True,
                })
        return entry

    def _add_transit_options(self, entry: dict, from_lat: float, from_lng: float,
                              dest_lat: float, dest_lng: float, dest_name: str,
                              group_size: int, budget: float, dest_nearby_bus: list, dest_nearby_metro: list,
                              dest_rail: list, is_long_dist: bool):
        """Add transit options to a destination entry. Returns list of transit_option dicts."""
        stop = entry["stop"]
        s_lat, s_lng = stop["lat"], stop["lng"]
        sname = stop["name"] if isinstance(stop.get("name"), str) else str(stop.get("name", ""))
        stop_dist_to_dest = _safe(self.haversine_distance(s_lat, s_lng, dest_lat, dest_lng))

        if stop_dist_to_dest <= 0.5:
            return []

        ride_types = [
            ("cab", "Uber Go / Ola Mini", 14, 3, 25, "🚕", 4),
            ("cab_xl", "Uber XL / Ola XL", 20, 3, 40, "🚐", 6),
            ("auto", "Auto", 10, 5, 15, "🛺", 3),
            ("bike", "Uber Moto / Rapido", 6, 2, 10, "🏍️", 1),
        ]
        global _gtfs
        all_transit = []

        # === BUS TRANSIT - Show all available bus routes at this stop ===
        if stop["type"] in ("bus", "metro"):
            gtfs = _ensure_gtfs()
            all_routes = self._cached_gtfs_routes(sname) if gtfs else []
            if all_routes:
                for route_info in all_routes[:20]:
                    rn = route_info["route_number"]
                    next_deps = route_info["next_departures"]

                    full_shape = self._cached_shape_path(rn)
                    if full_shape and not _route_goes_toward_dest(full_shape, s_lat, s_lng, dest_lat, dest_lng, rn, _gtfs):
                        continue

                    route_stops = self._cached_stops_toward(rn, s_lat, s_lng, dest_lat, dest_lng, max_stops=3)
                    if route_stops:
                        arrival = route_stops[0]
                        t_lat, t_lng = arrival["lat"], arrival["lng"]
                        arrival_name = arrival["stop_name"]
                        # MUST make at least 1km progress toward destination per hop
                        current_to_dest = _safe(self.haversine_distance(s_lat, s_lng, dest_lat, dest_lng))
                        arrival_to_dest = _safe(self.haversine_distance(t_lat, t_lng, dest_lat, dest_lng))
                        if arrival_to_dest > current_to_dest - 1.0:
                            continue
                        arrives_at_stop = True
                        shape_path = self._cached_shape_between(sname, arrival_name)
                    else:
                        # Skip routes where we can't find actual stops toward destination
                        continue

                    transit_dist = self.haversine_distance(s_lat, s_lng, t_lat, t_lng)
                    if transit_dist < 0.5:
                        continue
                    bf = max(6, round(db.get_bmtc_ordinary_fare(transit_dist) or 6))
                    total = bf * group_size
                    if budget and total > budget: continue
                    bus_times_list = [{"departure_time": t, "route": rn} for t in next_deps]

                    dropoff_dist = _safe(self.haversine_distance(t_lat, t_lng, dest_lat, dest_lng))

                    # === Next transit: bus & metro connections at arrival point ===
                    next_transit = self._build_next_transit(
                        t_lat, t_lng, sname, dest_lat, dest_lng, dest_name,
                        group_size, budget, dest_nearby_metro, ride_types, arrival_name, depth=2
                    )

                    # Build the transit option
                    topt = {
                        "mode": "bus_ordinary", "label": f"Bus {rn}", "icon": "🚌",
                        "route_number": rn,
                        "from": sname, "to": arrival_name,
                        "distance_km": round(transit_dist, 2),
                        "duration_minutes": round(transit_dist * 4),
                        "fare": total, "per_person": bf,
                        "from_lat": s_lat, "from_lng": s_lng,
                        "to_lat": t_lat, "to_lng": t_lng,
                        "arrives_at_stop": arrives_at_stop,
                        "bus_times": bus_times_list[:5],
                        "transit_type": "bus",
                        "path": shape_path or full_shape or self._interpolate_path(s_lat, s_lng, t_lat, t_lng),
                        "next_transit": next_transit,
                    }
                    all_transit.append(topt)

                    # AC Vajra variant
                    ac_bf = max(10, round(db.get_bmtc_ac_fare(transit_dist) or 10))
                    ac_total = ac_bf * group_size
                    if not budget or ac_total <= budget:
                        ac_topt = {
                            "mode": "bus_ac_vajra", "label": f"Bus {rn} AC", "icon": "🚌",
                            "route_number": rn,
                            "from": sname, "to": arrival_name,
                            "distance_km": round(transit_dist, 2),
                            "duration_minutes": round(transit_dist * 3.5),
                            "fare": ac_total, "per_person": ac_bf,
                            "from_lat": s_lat, "from_lng": s_lng,
                            "to_lat": t_lat, "to_lng": t_lng,
                            "arrives_at_stop": arrives_at_stop,
                            "bus_times": bus_times_list[:5],
                            "transit_type": "bus",
                            "path": shape_path or full_shape or self._interpolate_path(s_lat, s_lng, t_lat, t_lng),
                            "next_transit": next_transit,
                        }
                        all_transit.append(ac_topt)

        # === KIA BUS (Airport Buses) ===
        if db.kia_routes and stop_dist_to_dest > 3:
            for route_id, route_data in db.kia_routes.items():
                stops_list = route_data.get("stops", [])
                for i, s in enumerate(stops_list):
                    if sname.lower() in s["stop_name"].lower() or s["stop_name"].lower() in sname.lower():
                        next_stops = stops_list[i+1:i+4]
                        if not next_stops:
                            break
                        kia_fare = next_stops[-1].get("fare", 0) - s.get("fare", 0)
                        if kia_fare <= 0:
                            kia_fare = 210
                        total_kia = kia_fare * group_size
                        if budget and total_kia > budget: continue
                        kia_dest_stop = next_stops[-1]
                        all_transit.append({
                            "mode": "bus_ac_vajra", "label": f"KIA {route_id}", "icon": "🚌",
                            "route_number": route_id,
                            "from": sname, "to": kia_dest_stop["stop_name"],
                            "distance_km": round(stop_dist_to_dest, 2),
                            "duration_minutes": round(stop_dist_to_dest * 3),
                            "fare": total_kia, "per_person": kia_fare,
                            "from_lat": s_lat, "from_lng": s_lng,
                            "to_lat": kia_dest_stop.get("lat", dest_lat),
                            "to_lng": kia_dest_stop.get("lng", dest_lng),
                            "arrives_at_stop": True,
                            "transit_type": "bus",
                        })
                        break

        # === METRO TRANSIT - only show if valid line path exists and within operating hours ===
        if stop["type"] == "metro" and _is_metro_operating():
            seen_dest = set()
            for dm in dest_nearby_metro[:4]:
                dm_name = dm.get("name", "")
                if dm_name in seen_dest:
                    continue
                seen_dest.add(dm_name)
                transit_dist = _safe(self.haversine_distance(s_lat, s_lng, dm["lat"], dm["lng"]))
                if transit_dist < 0.5: continue
                metro_path = db.get_metro_line_path(sname, dm_name)
                if not metro_path:
                    continue
                mf = round(db.get_metro_fare(transit_dist) or 15)
                total = mf * group_size
                if budget and total > budget: continue
                line_used = stop.get("line", dm.get("line", "Metro"))
                # Chain metro→bus transfers from destination metro station
                metro_next_transit = []
                dm_dest_dist = _safe(self.haversine_distance(dm["lat"], dm["lng"], dest_lat, dest_lng))
                if dm_dest_dist > 1.5:
                    metro_next_transit = self._build_next_transit(
                        dm["lat"], dm["lng"], sname, dest_lat, dest_lng, dest_name,
                        group_size, budget, dest_nearby_metro, ride_types, dm_name, depth=2
                    )
                all_transit.append({
                    "mode": "metro", "label": f"Metro to {dm_name}", "icon": "🚇",
                    "route_number": line_used,
                    "from": sname, "to": dm_name,
                    "distance_km": round(transit_dist, 2),
                    "duration_minutes": round(transit_dist * 2),
                    "fare": total, "per_person": mf,
                    "from_lat": _safe(s_lat), "from_lng": _safe(s_lng),
                    "to_lat": _safe(dm.get("lat")), "to_lng": _safe(dm.get("lng")),
                    "arrives_at_stop": True,
                    "transit_type": "metro",
                    "path": metro_path,
                    "next_transit": metro_next_transit,
                })

        # === TRAIN TRANSIT ===
        if stop["type"] == "railway" and dest_rail and is_long_dist:
            for dr in dest_rail[:2]:
                train_dist = _safe(self.haversine_distance(s_lat, s_lng, dr["lat"], dr["lng"]))
                if train_dist < 10: continue
                train_fare_pp = max(15, round(train_dist * 0.8))
                total_fare = train_fare_pp * group_size
                if budget and total_fare > budget: continue
                train_options = _get_train_options(sname, dr["name"])
                for tn, tname_d, dep_time, arr_time in train_options[:3]:
                    dur = int((int(arr_time[:2])*60+int(arr_time[3:5])) - (int(dep_time[:2])*60+int(dep_time[3:5])))
                    if dur <= 0: dur = round(train_dist * 1.2)
                    all_transit.append({
                        "mode": "train", "label": f"Train {tn} {tname_d}", "icon": "🚆",
                        "route_number": tn,
                        "from": sname, "to": dr["name"],
                        "distance_km": round(train_dist, 2), "duration_minutes": dur,
                        "fare": total_fare, "per_person": train_fare_pp,
                        "from_lat": _safe(stop.get("lat")), "from_lng": _safe(stop.get("lng")),
                        "to_lat": _safe(dr.get("lat")), "to_lng": _safe(dr.get("lng")),
                        "arrives_at_stop": True, "transit_type": "train",
                        "departure_time": dep_time, "arrival_time": arr_time,
                        "next_transit": [],
                        "final_options": [],
                    })

        # === FINAL MILE for ALL transit options (bus/walk/ride to destination) ===
        for topt in all_transit:
            t_lat, t_lng = topt["to_lat"], topt["to_lng"]
            tname = topt["to"]
            fdist = _safe(self.haversine_distance(t_lat, t_lng, dest_lat, dest_lng))
            topt["final_options"] = []
            topt["dropoff_walk_min"] = round(fdist * 12)
            topt["dropoff_to_dest_km"] = round(fdist, 2)
            # Walk if within 2km
            if fdist <= 2.0:
                topt["final_options"].append({
                    "mode": "walk", "label": "Walk to Destination", "icon": "🚶",
                    "from": tname, "to": dest_name,
                    "distance_km": round(fdist, 2), "duration_minutes": round(fdist * 12),
                    "fare": 0, "per_person": 0,
                    "from_lat": t_lat, "from_lng": t_lng,
                    "to_lat": dest_lat, "to_lng": dest_lng,
                    "arrives_at_stop": False,
                    "path": self._interpolate_path(t_lat, t_lng, dest_lat, dest_lng, num_points=8),
                })
            # Bus final mile: find buses from drop-off that go toward dest
            if fdist > 0.5 and isinstance(topt.get("transit_type"), str) and topt["transit_type"] in ("bus", "metro") and _gtfs:
                all_routes_dropoff = self._cached_gtfs_routes(tname)
                for final_route_info in all_routes_dropoff[:2]:
                    frn = final_route_info["route_number"]
                    fr_shape = self._cached_shape_path(frn)
                    if fr_shape and _route_goes_toward_dest(fr_shape, t_lat, t_lng, dest_lat, dest_lng, frn, _gtfs):
                        fr_stops = self._cached_stops_toward(frn, t_lat, t_lng, dest_lat, dest_lng, max_stops=2)
                        if fr_stops:
                            fr_arrive = fr_stops[0]
                            fr_dist = _safe(self.haversine_distance(t_lat, t_lng, fr_arrive["lat"], fr_arrive["lng"]))
                            if fr_dist > 0.5 and fr_dist < fdist - 0.5:
                                fr_bf = max(6, round(db.get_bmtc_ordinary_fare(fr_dist) or 6))
                                fr_total = fr_bf * group_size
                                if not budget or fr_total <= budget:
                                    topt["final_options"].append({
                                        "mode": "bus_ordinary", "label": f"Bus {frn}", "icon": "🚌",
                                        "route_number": frn, "from": tname, "to": fr_arrive["stop_name"],
                                        "distance_km": round(fr_dist, 2), "duration_minutes": round(fr_dist * 4),
                                        "fare": fr_total, "per_person": fr_bf,
                                        "from_lat": t_lat, "from_lng": t_lng,
                                        "to_lat": _safe(fr_arrive["lat"]), "to_lng": _safe(fr_arrive["lng"]),
                                        "arrives_at_stop": True, "transit_type": "bus",
                                        "path": self._cached_shape_between(tname, fr_arrive["stop_name"]) or self._interpolate_path(t_lat, t_lng, fr_arrive["lat"], fr_arrive["lng"]),
                                        "final_options": [], "next_transit": []})
            # Ride options if distance >= 1km AND not already having a bus final that fits budget
            has_bus_final = any(o.get("mode","").startswith("bus") for o in topt["final_options"])
            if fdist >= 1.0 and (not has_bus_final or not budget):
                for mode, label, per_km, tpk, base, icon, cap in ride_types:
                    if group_size > cap: continue
                    pp = round(base + fdist * per_km)
                    total = pp * group_size
                    if budget and total > budget: continue
                    if budget and has_bus_final and mode not in ("walk",):
                        continue
                    topt["final_options"].append({
                        "mode": mode, "label": label, "icon": icon,
                        "from": tname, "to": dest_name,
                        "distance_km": round(fdist, 2), "duration_minutes": round(fdist * tpk),
                        "fare": total, "per_person": pp, "group_capacity": cap,
                        "from_lat": t_lat, "from_lng": t_lng,
                        "to_lat": dest_lat, "to_lng": dest_lng,
                        "arrives_at_stop": False,
                        "path": self._interpolate_path(t_lat, t_lng, dest_lat, dest_lng, num_points=8),
                    })

        # Sort transit options by relevance: closer to dest + faster + cheaper first
        def _relevance_score(topt):
            dist_to_dest = _safe(self.haversine_distance(topt.get("to_lat", dest_lat), topt.get("to_lng", dest_lng), dest_lat, dest_lng))
            score = 0
            score -= dist_to_dest * 10
            score -= topt.get("duration_minutes", 60) * 0.5
            score -= topt.get("fare", 0) * 0.1
            if topt.get("transit_type") == "metro":
                score += 15
            if topt.get("next_transit"):
                score -= 5
            if topt.get("final_options"):
                walk_final = any(o.get("mode") == "walk" for o in topt.get("final_options", []))
                if walk_final:
                    score += 10
            return score
        all_transit.sort(key=_relevance_score, reverse=True)
        entry["transit_options"] = all_transit
        return all_transit

    def _coord_key(self, lat, lng):
        return f"{round(lat,3)},{round(lng,3)}"

    def _is_visited(self, lat, lng, visited_set):
        """Check if a coordinate is within 300m of any visited point."""
        for v in list(visited_set):
            try:
                parts = v.split(",")
                vlat, vlng = float(parts[0]), float(parts[1])
                if _haversine_dist(lat, lng, vlat, vlng) < 0.3:
                    return True
            except:
                pass
        return False

    def _cached_gtfs_routes(self, stop_name):
        if not hasattr(self, '_gtfs_route_cache'):
            self._gtfs_route_cache = {}
        key = str(stop_name)
        if key not in self._gtfs_route_cache:
            self._gtfs_route_cache[key] = _gtfs.get_all_routes_at_stop(stop_name) if _gtfs else []
        return self._gtfs_route_cache[key]

    def _cached_shape_path(self, route_number):
        if not hasattr(self, '_shape_cache'):
            self._shape_cache = {}
        key = str(route_number).strip().upper()
        if key not in self._shape_cache:
            self._shape_cache[key] = _gtfs.get_shape_path_for_route(route_number) if _gtfs else None
        return self._shape_cache[key]

    def _cached_stops_toward(self, route_number, from_lat, from_lng, dest_lat, dest_lng, max_stops=3):
        if not hasattr(self, '_stops_toward_cache'):
            self._stops_toward_cache = {}
        key = f"{route_number}|{round(from_lat,4)}|{round(from_lng,4)}|{round(dest_lat,4)}|{round(dest_lng,4)}|{max_stops}"
        if key not in self._stops_toward_cache:
            self._stops_toward_cache[key] = _gtfs.find_stops_on_route_toward_dest(route_number, from_lat, from_lng, dest_lat, dest_lng, max_stops) if _gtfs else []
        return self._stops_toward_cache[key]

    def _cached_shape_between(self, from_name, to_name):
        if not hasattr(self, '_shape_between_cache'):
            self._shape_between_cache = {}
        key = f"{from_name}|{to_name}"
        if key not in self._shape_between_cache:
            self._shape_between_cache[key] = _gtfs.get_shape_between_stops(from_name, to_name) if _gtfs else None
        return self._shape_between_cache[key]

    def _clear_caches(self):
        for attr in ['_gtfs_route_cache', '_shape_cache', '_stops_toward_cache', '_shape_between_cache']:
            if hasattr(self, attr):
                delattr(self, attr)

    def _build_next_transit(self, t_lat, t_lng, exclude_name, dest_lat, dest_lng, dest_name,
                            group_size, budget, dest_nearby_metro, ride_types, arrival_name="", depth=2,
                            visited_stops=None):
        _ensure_gtfs()
        next_transit = []
        dropoff_dist = _safe(self.haversine_distance(t_lat, t_lng, dest_lat, dest_lng))

        if dropoff_dist <= 1.5:
            return next_transit

        if visited_stops is None:
            visited_stops = set()
        visited_stops.add(self._coord_key(t_lat, t_lng))
        exclude_lower = exclude_name.lower() if exclude_name else ""

        def _add_final_walk(nt2_name, nt2_lat, nt2_lng, nt2_dist):
            return [{
                "mode": "walk", "label": "Walk to Destination", "icon": "🚶",
                "from": nt2_name, "to": dest_name, "distance_km": round(nt2_dist, 2),
                "duration_minutes": round(nt2_dist * 12), "fare": 0, "per_person": 0,
                "from_lat": nt2_lat, "from_lng": nt2_lng, "to_lat": dest_lat, "to_lng": dest_lng,
                "arrives_at_stop": False,
                "path": self._interpolate_path(nt2_lat, nt2_lng, dest_lat, dest_lng, num_points=8),
            }]

        def _make_bus_transit(route_info, stop_name, stop_lat, stop_lng, dest_name_label, n_lat, n_lng, n_name, nt2_dist, depth_left, visited):
            rn2 = route_info["route_number"]
            shape_path2 = self._cached_shape_path(rn2)
            route_stops2 = self._cached_stops_toward(rn2, stop_lat, stop_lng, dest_lat, dest_lng, max_stops=2)
            if not route_stops2:
                return None
            arrive2 = route_stops2[0]
            t2_dist = _safe(self.haversine_distance(stop_lat, stop_lng, arrive2["lat"], arrive2["lng"]))
            if t2_dist < 0.5:
                return None
            next_deps2 = route_info.get("next_departures", [])
            n_lat2, n_lng2 = arrive2["lat"], arrive2["lng"]
            n_name2 = arrive2["stop_name"]
            n_dist2 = _safe(self.haversine_distance(n_lat2, n_lng2, dest_lat, dest_lng))
            arrival_hub = any(h in n_name2.lower() for h in _MAJOR_HUBS)
            if not arrival_hub and n_dist2 >= dropoff_dist - 0.5:
                return None
            bf2 = max(6, round(db.get_bmtc_ordinary_fare(t2_dist) or 6))
            t2_total = bf2 * group_size
            if budget and t2_total > budget:
                return None
            nt2_path = self._cached_shape_between(stop_name, n_name2) or shape_path2 or self._interpolate_path(stop_lat, stop_lng, n_lat2, n_lng2)
            nt2_final = []
            if n_dist2 <= 2.0:
                nt2_final = _add_final_walk(n_name2, n_lat2, n_lng2, n_dist2)
            nt2_next = []
            if depth_left > 1 and n_dist2 > 1.5:
                nt2_next = self._build_next_transit(
                    n_lat2, n_lng2, n_name2, dest_lat, dest_lng, dest_name,
                    group_size, budget, dest_nearby_metro, ride_types, n_name2, depth=depth_left - 1,
                    visited_stops=visited.copy()
                )
            return {
                "mode": "bus_ordinary", "label": f"Bus {rn2}", "icon": "🚌",
                "route_number": rn2, "from": stop_name, "to": n_name2,
                "distance_km": round(t2_dist, 2), "duration_minutes": round(t2_dist * 4),
                "fare": t2_total, "per_person": bf2,
                "from_lat": _safe(stop_lat), "from_lng": _safe(stop_lng),
                "to_lat": _safe(n_lat2), "to_lng": _safe(n_lng2),
                "arrives_at_stop": True, "transit_type": "bus",
                "path": nt2_path,
                "bus_times": [{"departure_time": t, "route": rn2} for t in next_deps2[:3]],
                "next_transit": nt2_next,
                "final_options": nt2_final,
            }

        # STEP 1: buses at SAME arrival stop (most common: get off bus A, board bus B at same stop)
        if arrival_name and _gtfs:
            same_stop_routes = self._cached_gtfs_routes(arrival_name)
            for route_info in same_stop_routes[:8]:
                rn = route_info["route_number"]
                if rn.lower() == exclude_lower:
                    continue
                shape_path = self._cached_shape_path(rn)
                if shape_path and not _route_goes_toward_dest(shape_path, t_lat, t_lng, dest_lat, dest_lng, rn, _gtfs):
                    continue
                item = _make_bus_transit(route_info, arrival_name, t_lat, t_lng, dest_name, t_lat, t_lng, "", 0, depth, visited_stops)
                if item:
                    next_transit.append(item)

        # STEP 2: then nearby stops
        nearby_arrival_bus = db.find_nearby_bus_stops(t_lat, t_lng, 0.5) or []
        for abs in nearby_arrival_bus[:3]:
            aname = abs.get("name", "")
            aname_lower = aname.lower()
            if aname_lower == exclude_lower or aname_lower == (arrival_name or "").lower():
                continue
            if self._is_visited(abs["lat"], abs["lng"], visited_stops):
                continue
            visited_stops.add(self._coord_key(abs["lat"], abs["lng"]))
            gtfs_at_arrival = self._cached_gtfs_routes(aname) if _gtfs else []
            for route_info in gtfs_at_arrival[:2]:
                rn2 = route_info["route_number"]
                shape_path2 = self._cached_shape_path(rn2)
                if shape_path2 and not _route_goes_toward_dest(shape_path2, abs["lat"], abs["lng"], dest_lat, dest_lng, rn2, _gtfs):
                    continue
                item = _make_bus_transit(route_info, aname, abs["lat"], abs["lng"], dest_name, abs["lat"], abs["lng"], "", 0, depth, visited_stops)
                if item:
                    next_transit.append(item)

        # STEP 3: Metro at arrival point
        if _is_metro_operating():
            try:
                nearby_metro_at_arrival = db.find_nearby_metro_stations(t_lat, t_lng, 1.5) or []
                for nm in nearby_metro_at_arrival[:1]:
                    nm_line = nm.get("line", "")
                    nm_name = nm["name"]
                    best_dm = None
                    best_dm_dist = float("inf")
                    m_stations = getattr(db, "metro_stations", [])
                    for station in m_stations:
                        if station.get("line") == nm_line and station["name"].lower() != nm_name.lower():
                            s_dist = _safe(self.haversine_distance(station["lat"], station["lng"], dest_lat, dest_lng))
                            if s_dist < best_dm_dist:
                                mpath = db.get_metro_line_path(nm_name, station["name"])
                                if mpath:
                                    best_dm_dist = s_dist
                                    best_dm = station
                    if best_dm:
                        dm = best_dm
                        dm_dist = _safe(self.haversine_distance(nm["lat"], nm["lng"], dm["lat"], dm["lng"]))
                        if dm_dist > 0.5:
                            dm_lat, dm_lng = dm["lat"], dm["lng"]
                            dm_name = dm["name"]
                            nm_dist_to_dest = _safe(self.haversine_distance(nm["lat"], nm["lng"], dest_lat, dest_lng))
                            dest_to_dm = _safe(self.haversine_distance(dm_lat, dm_lng, dest_lat, dest_lng))
                            if dest_to_dm > nm_dist_to_dest * 1.5:
                                continue
                            dm_fare = round(db.get_metro_fare(dm_dist) or 15)
                            dm_total = dm_fare * group_size
                            if not budget or dm_total <= budget:
                                dm_final = []
                                if dest_to_dm <= 2.0:
                                    dm_final = _add_final_walk(dm_name, dm_lat, dm_lng, dest_to_dm)
                                dm_next_transit = []
                                if depth > 1 and dest_to_dm > 1.5:
                                    dm_next_transit = self._build_next_transit(
                                        dm_lat, dm_lng, dm_name, dest_lat, dest_lng, dest_name,
                                        group_size, budget, dest_nearby_metro, ride_types, dm_name, depth=depth - 1,
                                        visited_stops=visited_stops.copy()
                                    )
                                next_transit.append({
                                    "mode": "metro", "label": f"Metro {nm_name} → {dm_name}", "icon": "🚇",
                                    "route_number": nm_line, "from": nm_name, "to": dm_name,
                                    "distance_km": round(dm_dist, 2), "duration_minutes": round(dm_dist * 2 + 5),
                                    "fare": dm_total, "per_person": dm_fare,
                                    "from_lat": _safe(nm.get("lat")), "from_lng": _safe(nm.get("lng")),
                                    "to_lat": _safe(dm_lat), "to_lng": _safe(dm_lng),
                                    "arrives_at_stop": True, "transit_type": "metro",
                                    "path": mpath, "final_options": dm_final, "next_transit": dm_next_transit,
                                })
            except Exception:
                pass
        return next_transit

    def _build_single_segment(self, from_lat: float, from_lng: float, from_name: str,
                               dest_lat: float, dest_lng: float, dest_name: str,
                               group_size: int, budget: float, segment_index: int) -> dict:
        """Build a single segment from 'from' location: direct options + nearby stops with reach + transit options."""
        direct_dist = _safe(self.haversine_distance(from_lat, from_lng, dest_lat, dest_lng))
        global _gtfs
        _ensure_gtfs()
        segment = {
            "segment_index": segment_index,
            "from": {"name": from_name, "lat": from_lat, "lng": from_lng},
            "direct_options": [],
            "destinations": [],
        }

        # Direct options
        self._add_direct_options(segment["direct_options"], from_lat, from_lng, from_name,
                                  dest_lat, dest_lng, dest_name, group_size, budget)

        # Nearby stops - expanded search radius to 2km for bus, 3km for metro
        nearby_bus = db.find_nearby_bus_stops(from_lat, from_lng, 2.0) or []
        nearby_metro = db.find_nearby_metro_stations(from_lat, from_lng, 3.0) or []
        nearby_rail = db.find_nearby_railway_stations(from_lat, from_lng, 15.0) or []
        dest_rail = db.find_nearby_railway_stations(dest_lat, dest_lng, 30.0) or []
        is_long_dist = self._is_outside_bengaluru(dest_lat, dest_lng) or direct_dist > 40
        dest_nearby_bus = db.find_nearby_bus_stops(dest_lat, dest_lng, 1.0) or []
        dest_nearby_metro = db.find_nearby_metro_stations(dest_lat, dest_lng, 2.0) or []

        processed = set()
        all_entries = []

        # Bus stops - only show stops with actual GTFS transport data
        for stop in nearby_bus[:8]:
            sname = stop.get("name", "Bus Stop")
            key = f"bus_{sname}"
            if key in processed: continue
            processed.add(key)
            # Skip stops with no GTFS data (no buses available)
            stop_dist = _safe(self.haversine_distance(from_lat, from_lng, stop["lat"], stop["lng"]))
            has_gtfs = _has_gtfs_route(sname)
            if not has_gtfs and stop_dist > 2.0:
                continue
            # Skip if stop is much farther from destination AND not a hub
            current_to_dest = _safe(self.haversine_distance(from_lat, from_lng, dest_lat, dest_lng))
            stop_to_dest = _safe(self.haversine_distance(stop["lat"], stop["lng"], dest_lat, dest_lng))
            is_stop_hub = any(h in sname.lower() for h in _MAJOR_HUBS)
            if not is_stop_hub and stop_to_dest > current_to_dest * 1.5 and stop_dist > 1.0:
                continue
            entry = self._add_reach_options(from_lat, from_lng, from_name,
                                             sname, stop["lat"], stop["lng"], "bus",
                                             group_size, budget)
            if entry:
                self._add_transit_options(entry, from_lat, from_lng,
                                           dest_lat, dest_lng, dest_name,
                                           group_size, budget, dest_nearby_bus, dest_nearby_metro,
                                           dest_rail, is_long_dist)
                all_entries.append(entry)

        # Metro stations
        for station in nearby_metro[:6]:
            sname = station.get("name", "Metro Station")
            key = f"metro_{sname}"
            if key in processed: continue
            processed.add(key)
            entry = self._add_reach_options(from_lat, from_lng, from_name,
                                             sname, station["lat"], station["lng"], "metro",
                                             group_size, budget)
            if entry:
                entry["stop"]["line"] = station.get("line", "")
                self._add_transit_options(entry, from_lat, from_lng,
                                           dest_lat, dest_lng, dest_name,
                                           group_size, budget, dest_nearby_bus, dest_nearby_metro,
                                           dest_rail, is_long_dist)
                all_entries.append(entry)

        # Railway stations
        if nearby_rail and is_long_dist:
            for station in nearby_rail[:5]:
                sname = station.get("name", "Railway Station")
                key = f"rail_{sname}"
                if key in processed: continue
                processed.add(key)
                entry = self._add_reach_options(from_lat, from_lng, from_name,
                                                 sname, station["lat"], station["lng"], "railway",
                                                 group_size, budget)
                if entry:
                    self._add_transit_options(entry, from_lat, from_lng,
                                               dest_lat, dest_lng, dest_name,
                                               group_size, budget, dest_nearby_bus, dest_nearby_metro,
                                               dest_rail, is_long_dist)
                    all_entries.append(entry)

        # Filter destinations: remove those with no reach options AND no transit options
        all_entries = [
            d for d in all_entries
            if (d.get("reach_options") and len(d["reach_options"]) > 0) or
               (d.get("transit_options") and len(d["transit_options"]) > 0)
        ]
        # Sort by relevance: closest to source first, then most transit options
        def _dest_score(de):
            dlng = de["stop"]["lng"]
            dlat = de["stop"]["lat"]
            score = 0
            score -= _safe(self.haversine_distance(from_lat, from_lng, dlat, dlng)) * 2
            score -= _safe(self.haversine_distance(dlat, dlng, dest_lat, dest_lng)) * 0.5
            score += len(de.get("transit_options", [])) * 3
            if de.get("stop", {}).get("type") == "metro":
                score += 5
            return score
        all_entries.sort(key=_dest_score, reverse=True)
        max_dest = 6 if segment_index == 0 else 4
        segment["destinations"] = all_entries[:max_dest]
        return segment

    def _is_hub_or_close_to_dest(self, lat, lng, dest_lat, dest_lng, stop_name=""):
        dist = _safe(self.haversine_distance(lat, lng, dest_lat, dest_lng))
        if dist <= 5.0:
            return True
        return any(h in stop_name.lower() for h in _MAJOR_HUBS)

    def get_all_segments(self, from_lat: float, from_lng: float, from_name: str,
                          dest_lat: float, dest_lng: float, dest_name: str,
                          group_size: int = 1, budget: float = None, max_depth: int = 3) -> dict:
        self._clear_caches()
        segments = []
        visited_pts = set()

        seg0 = self._build_single_segment(from_lat, from_lng, from_name,
                                           dest_lat, dest_lng, dest_name,
                                           group_size, budget, 0)
        segments.append(seg0)
        next_from_map = {}

        for dest_entry in seg0["destinations"]:
            for topt in dest_entry.get("transit_options", []):
                if topt.get("to_lat") and topt.get("to_lng"):
                    tlat, tlng = topt["to_lat"], topt["to_lng"]
                    ardist = _safe(self.haversine_distance(tlat, tlng, dest_lat, dest_lng))
                    if 0.05 < ardist <= 50:
                        nk = f"{round(tlat,4)},{round(tlng,4)}"
                        stop_name = topt.get("to", "")
                        if nk not in visited_pts and nk not in next_from_map and self._is_hub_or_close_to_dest(tlat, tlng, dest_lat, dest_lng, stop_name):
                            next_from_map[nk] = (tlat, tlng, stop_name)
                            topt["needs_next_segment"] = True

        depth = 1
        max_per_level = 2
        while next_from_map and depth < max_depth and len(segments) < 5:
            new_map = {}
            level_count = 0
            for nk, (nl, ng, nn) in next_from_map.items():
                if nk in visited_pts:
                    continue
                if level_count >= max_per_level:
                    break
                visited_pts.add(nk)
                next_seg = self._build_single_segment(nl, ng, nn,
                                                       dest_lat, dest_lng, dest_name,
                                                       group_size, budget, depth)
                segments.append(next_seg)
                seg_arr_idx = len(segments) - 1
                level_count += 1

                for prev_seg in segments:
                    if prev_seg["segment_index"] >= depth:
                        continue
                    for de in prev_seg["destinations"]:
                        for topt in de.get("transit_options", []):
                            tmk = f"{round(topt.get('to_lat',0),4)},{round(topt.get('to_lng',0),4)}"
                            if tmk == nk:
                                topt["next_segment_index"] = seg_arr_idx
                                topt.pop("needs_next_segment", None)

                for de in next_seg["destinations"]:
                    for topt in de.get("transit_options", []):
                        if topt.get("to_lat") and topt.get("to_lng"):
                            tlat2, tlng2 = topt["to_lat"], topt["to_lng"]
                            ardist2 = _safe(self.haversine_distance(tlat2, tlng2, dest_lat, dest_lng))
                            if 0.05 < ardist2 <= 50:
                                tmk2 = f"{round(tlat2,4)},{round(tlng2,4)}"
                                stop_name2 = topt.get("to", "")
                                if tmk2 not in visited_pts and tmk2 not in new_map and self._is_hub_or_close_to_dest(tlat2, tlng2, dest_lat, dest_lng, stop_name2):
                                    new_map[tmk2] = (tlat2, tlng2, stop_name2)
                                    topt["needs_next_segment"] = True

            next_from_map = new_map
            depth += 1

        return {
            "source": {"lat": from_lat, "lng": from_lng, "name": from_name},
            "dest": {"lat": dest_lat, "lng": dest_lng, "name": dest_name},
            "segments": segments,
            "total_segments": len(segments),
        }

    def _topsis_score(self, route: dict, budget: float = None, group_size: int = 1) -> tuple[int, str]:
        fare = route.get("total_fare", 100)
        duration = route.get("total_duration_minutes", 60)
        walk = route.get("total_walking_km", 0)
        distance = route.get("total_distance_km", 10)
        route_type = route.get("type", "")

        fare_score = max(0, 100 - (fare / 10))
        time_score = max(0, 100 - (duration / 2))
        walk_score = max(0, 100 - (walk * 15))

        comfort_map = {
            "metro_interchange": 85, "metro": 85, "bus_ac_vajra": 70,
            "kia_bus": 75, "bus_ordinary": 50, "bus_to_metro": 70,
            "metro_to_bus": 65, "car": 90, "cab": 85, "walk": 40
        }
        comfort = comfort_map.get(route_type, 60)

        parts = []
        parts.append(f"fare {fare_score:.0f}/100 × 25%")
        parts.append(f"time {time_score:.0f}/100 × 30%")
        parts.append(f"walk {walk_score:.0f}/100 × 15%")
        parts.append(f"comfort {comfort:.0f}/100 × 20%")

        final_score = int(fare_score * 0.25 + time_score * 0.30 + walk_score * 0.15 + comfort * 0.20)

        # Budget bonus: prefer routes well under budget
        bonus_parts = []
        if budget and budget > 0:
            budget_ratio = fare / budget
            if budget_ratio <= 0.4:
                final_score += 10
                bonus_parts.append("budget save +10")
            elif budget_ratio <= 0.7:
                final_score += 5
                bonus_parts.append("budget save +5")
            elif budget_ratio > 1.0:
                final_score -= 15
                bonus_parts.append("over budget -15")
            elif budget_ratio > 0.9:
                final_score -= 5
                bonus_parts.append("near limit -5")

        # Group size: cheaper per-person = better
        if group_size > 1 and fare > 0:
            pp = fare / group_size
            if pp <= 30:
                final_score += 5
                bonus_parts.append(f"cheap pp ₹{round(pp)} +5")

        if route_type in ("metro", "metro_interchange"):
            final_score += 5
            bonus_parts.append("metro +5")
        if route.get("route_numbers"):
            final_score += 3
            bonus_parts.append("known routes +3")

        explanation = " + ".join(parts)
        if bonus_parts:
            explanation += " | " + " + ".join(bonus_parts)

        return max(10, min(99, final_score)), explanation

    def __init__(self):
        self._path_cache = {}

    def _interpolate_path(self, slat, slng, dlat, dlng, num_points=12):
        """Generate interpolated points along great circle if OSRM fails.
        Adds slight curvature to avoid dead-straight lines."""
        import math, random
        points = []
        for i in range(num_points + 1):
            t = i / num_points
            lat = slat + (dlat - slat) * t
            lng = slng + (dlng - slng) * t
            points.append([round(lat, 6), round(lng, 6)])
        # Slight mid-route bulge to look more road-like
        if num_points >= 4 and _haversine_dist(slat, slng, dlat, dlng) > 1.0:
            mid = num_points // 2
            bulge = _haversine_dist(slat, slng, dlat, dlng) * 0.008
            angle = math.atan2(dlat - slat, dlng - slng) + math.pi / 3
            for idx in [mid - 1, mid, mid + 1]:
                if 0 < idx < len(points):
                    points[idx][0] += math.sin(angle) * bulge * (0.5 if idx != mid else 1.0)
                    points[idx][1] += math.cos(angle) * bulge * (0.5 if idx != mid else 1.0)
        return points

    async def get_graphhopper_path_between(self, slat, slng, dlat, dlng, profile="car"):
        key = ("gh", round(slat, 4), round(slng, 4), round(dlat, 4), round(dlng, 4), profile)
        if key in self._path_cache:
            return self._path_cache[key]
        if not settings.GRAPHHOPPER_API_KEY:
            return None
        vehicle = profile
        if profile == "driving":
            vehicle = "car"
        elif profile == "walking":
            vehicle = "foot"
        elif profile == "bike":
            vehicle = "bike"
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                url = f"{settings.GRAPHHOPPER_BASE_URL}/route?point={slat},{slng}&point={dlat},{dlng}&vehicle={vehicle}&locale=en&key={settings.GRAPHHOPPER_API_KEY}&points_encoded=false&instructions=true"
                resp = await client.get(url)
                if resp.status_code == 200:
                    data = resp.json()
                    if data.get("paths"):
                        path_data = data["paths"][0]
                        coords = path_data["points"]["coordinates"]
                        path = [[c[1], c[0]] for c in coords]
                        self._path_cache[key] = path
                        return path
        except Exception:
            pass
        return None

    async def get_osrm_path_between(self, slat, slng, dlat, dlng, profile="driving"):
        key = (round(slat, 4), round(slng, 4), round(dlat, 4), round(dlng, 4), profile)
        if key in self._path_cache:
            return self._path_cache[key]
        gh_path = await self.get_graphhopper_path_between(slat, slng, dlat, dlng, profile)
        if gh_path:
            self._path_cache[key] = gh_path
            return gh_path
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                url = f"{settings.OSRM_BASE_URL}/route/v1/{profile}/{slng},{slat};{dlng},{dlat}?overview=full&geometries=geojson"
                resp = await client.get(url)
                if resp.status_code == 200:
                    data = resp.json()
                    if data.get("code") == "Ok" and data.get("routes"):
                        coords = data["routes"][0]["geometry"]["coordinates"]
                        path = [[c[1], c[0]] for c in coords]
                        self._path_cache[key] = path
                        return path
        except:
            pass
        fallback = self._interpolate_path(slat, slng, dlat, dlng)
        self._path_cache[key] = fallback
        return fallback

    async def _add_leg_paths(self, route: dict):
        _ensure_gtfs()
        tasks = []
        leg_indices = []
        for i, leg in enumerate(route.get("legs", [])):
            mode = leg.get("mode", "")
            f_lat, f_lng = leg.get("from_lat"), leg.get("from_lng")
            t_lat, t_lng = leg.get("to_lat"), leg.get("to_lng")

            # Metro legs: use station-to-station rail path from DB
            if mode == "metro" and leg.get("from") and leg.get("to"):
                rail_path = db.get_metro_line_path(leg["from"], leg["to"])
                if rail_path:
                    route["legs"][i]["path"] = rail_path
                    continue

            # Bus legs: try GTFS shape between stops (instant, no HTTP call)
            if mode in ("bus_ordinary", "bus_ac_vajra", "kia_bus") and leg.get("from") and leg.get("to"):
                shape = _gtfs.get_shape_between_stops(leg["from"], leg["to"])
                if shape:
                    route["legs"][i]["path"] = [[lat, lng] for lat, lng in shape]
                    continue

            # Walking legs: OSRM walking profile; others: driving
            profile = "walking" if mode.startswith("walk") else "driving"

            if f_lat is not None and f_lng is not None and t_lat is not None and t_lng is not None:
                tasks.append(self.get_osrm_path_between(f_lat, f_lng, t_lat, t_lng, profile))
                leg_indices.append(i)
        if tasks:
            results = await asyncio.wait_for(asyncio.gather(*tasks), timeout=30.0)
            for idx, path in zip(leg_indices, results):
                route["legs"][idx]["path"] = path

    async def get_osrm_route(self, slat, slng, dlat, dlng):
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                url = f"{settings.OSRM_BASE_URL}/route/v1/driving/{slng},{slat};{dlng},{dlat}?overview=full&geometries=geojson&steps=true"
                resp = await client.get(url)
                if resp.status_code == 200:
                    data = resp.json()
                    if data.get("code") == "Ok" and data.get("routes"):
                        route = data["routes"][0]
                        steps_raw = route.get("legs", [{}])[0].get("steps", [])
                        steps = []
                        for s in steps_raw:
                            steps.append({
                                "instruction": s.get("maneuver", {}).get("instruction", ""),
                                "modifier": s.get("maneuver", {}).get("modifier", ""),
                                "name": s.get("name", ""),
                                "distance": round(s.get("distance", 0) / 1000, 2),
                                "duration": round(s.get("duration", 0) / 60, 1),
                                "bearing_after": s.get("maneuver", {}).get("bearing_after", 0),
                                "type": s.get("maneuver", {}).get("type", "")
                            })
                        return {
                            "distance_km": round(route["distance"] / 1000, 2),
                            "duration_minutes": round(route["duration"] / 60, 1),
                            "geometry": route["geometry"],
                            "steps": steps
                        }
        except Exception:
            pass
        return None

    async def get_driving_route(self, slat, slng, dlat, dlng):
        return await self.get_osrm_route(slat, slng, dlat, dlng)

transit_service = TransitService()
