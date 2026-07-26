import math, heapq
from typing import List, Dict, Tuple, Optional
from datetime import datetime
from backend.core.database import db
from backend.engine.gtfs_validator import gtfs_validator

MAX_WALK_KM = 0.8
LONG_WALK_KM = 1.5
METRO_WALK_KM = 1.5
TRANSFER_WALK_KM = 0.8
BUS_TO_DEST_WALK_KM = 0.8
METRO_TO_DEST_WALK_KM = 1.5

WALK_SPEED = 5.0
BUS_SPEED = 15.0
METRO_SPEED = 30.0
TRAIN_SPEED = 60.0

COST_TIME = 1.0
COST_WALK = 3.0
COST_WAIT = 4.0
COST_FARE = 0.02
COST_TRANSFER = 600.0

class _Node:
    def __init__(self, nid: str, name: str, lat: float, lng: float, ntype: str):
        self.id = nid
        self.name = name
        self.lat = lat
        self.lng = lng
        self.type = ntype

class _Edge:
    def __init__(self, from_id: str, to_id: str, mode: str,
                 distance_km: float, duration_minutes: float, cost: float,
                 fare: float = 0.0, polyline: list = None,
                 route_number: str = None, boarding_stop: str = None,
                 alighting_stop: str = None, departure_time: str = None,
                 instructions: str = None):
        self.from_id = from_id
        self.to_id = to_id
        self.mode = mode
        self.distance_km = distance_km
        self.duration_minutes = duration_minutes
        self.cost = cost
        self.fare = fare
        self.polyline = polyline or []
        self.route_number = route_number
        self.boarding_stop = boarding_stop
        self.alighting_stop = alighting_stop
        self.departure_time = departure_time
        self.instructions = instructions or ""


class TransitGraph:
    def __init__(self):
        self.nodes: Dict[str, _Node] = {}
        self.edges: Dict[str, List[_Edge]] = {}
        self.source_id = ""
        self.dest_id = ""
        self.source_lat = 0.0
        self.source_lng = 0.0
        self.dest_lat = 0.0
        self.dest_lng = 0.0
        self.direct_distance_km = 0.0

    def _hav(self, lat1, lng1, lat2, lng2):
        R = 6371
        dlat = (lat2 - lat1) * math.pi / 180
        dlng = (lng2 - lng1) * math.pi / 180
        a = math.sin(dlat/2)**2 + math.cos(lat1*math.pi/180) * math.cos(lat2*math.pi/180) * math.sin(dlng/2)**2
        return 2 * R * math.asin(math.sqrt(a))

    def _add_node(self, nid: str, name: str, lat: float, lng: float, ntype: str) -> str:
        if nid not in self.nodes:
            self.nodes[nid] = _Node(nid, name, lat, lng, ntype)
            self.edges[nid] = []
        return nid

    def _add_edge(self, from_id: str, to_id: str, mode: str, distance_km: float,
                  fare: float = 0.0, polyline: list = None, route_number: str = None,
                  boarding_stop: str = None, alighting_stop: str = None,
                  departure_time: str = None, instructions: str = None):
        if from_id not in self.nodes or to_id not in self.nodes:
            return

        speed_map = {"walk": WALK_SPEED, "bus": BUS_SPEED, "metro": METRO_SPEED, "train": TRAIN_SPEED}
        speed = speed_map.get(mode, 15.0)
        duration = (distance_km / speed) * 60

        cost = 0.0
        cost += COST_TIME * duration * 60
        if mode == "walk":
            cost += COST_WALK * duration * 60
        else:
            wait_penalty = 5 if mode in ("bus",) else 3
            cost += COST_WAIT * wait_penalty
            cost += COST_TRANSFER
        cost += COST_FARE * fare

        self.edges[from_id].append(_Edge(
            from_id=from_id, to_id=to_id, mode=mode,
            distance_km=round(distance_km, 3), duration_minutes=round(duration, 1),
            cost=round(cost, 1), fare=round(fare, 2), polyline=polyline,
            route_number=route_number, boarding_stop=boarding_stop,
            alighting_stop=alighting_stop, departure_time=departure_time,
            instructions=instructions or f"{mode} from {self.nodes[from_id].name} to {self.nodes[to_id].name}",
        ))

    def _has_path(self) -> bool:
        result = self.dijkstra()
        return result is not None

    def build(self, source_lat: float, source_lng: float, source_name: str,
              dest_lat: float, dest_lng: float, dest_name: str,
              group_size: int = 1, budget: float = None,
              max_walk_km: float = None):
        if max_walk_km is None:
            max_walk_km = MAX_WALK_KM

        self.nodes.clear()
        self.edges.clear()
        self.source_lat, self.source_lng = source_lat, source_lng
        self.dest_lat, self.dest_lng = dest_lat, dest_lng
        self.direct_distance_km = self._hav(source_lat, source_lng, dest_lat, dest_lng)

        src_id = self._add_node("source", source_name, source_lat, source_lng, "source")
        dst_id = self._add_node("dest", dest_name, dest_lat, dest_lng, "dest")
        self.source_id, self.dest_id = src_id, dst_id

        if self.direct_distance_km <= max_walk_km:
            self._add_edge(src_id, dst_id, "walk", self.direct_distance_km, 0,
                          instructions=f"Walk to {dest_name}")
            return

        walk_dist = max_walk_km
        walk_to_dest_dist = LONG_WALK_KM

        src_bus = db.find_nearby_bus_stops(source_lat, source_lng, walk_dist) or []
        src_metro = db.find_nearby_metro_stations(source_lat, source_lng, METRO_WALK_KM) or []
        dst_bus = db.find_nearby_bus_stops(dest_lat, dest_lng, walk_to_dest_dist) or []
        dst_metro = db.find_nearby_metro_stations(dest_lat, dest_lng, max(METRO_TO_DEST_WALK_KM, walk_to_dest_dist)) or []

        source_nodes = []
        for s in src_bus:
            nid = f"bus_{s['name']}"
            self._add_node(nid, s["name"], s["lat"], s["lng"], "bus_stop")
            dist = self._hav(source_lat, source_lng, s["lat"], s["lng"])
            if dist <= walk_dist:
                self._add_edge(src_id, nid, "walk", dist, instructions=f"Walk to {s['name']}")
                source_nodes.append(nid)

        for s in src_metro:
            nid = f"metro_{s['name']}"
            self._add_node(nid, s["name"], s["lat"], s["lng"], "metro_station")
            dist = self._hav(source_lat, source_lng, s["lat"], s["lng"])
            if dist <= METRO_WALK_KM:
                self._add_edge(src_id, nid, "walk", dist, instructions=f"Walk to {s['name']} Metro")
                source_nodes.append(nid)

        dest_nodes = []
        for s in dst_bus:
            nid = f"dest_bus_{s['name']}"
            self._add_node(nid, s["name"], s["lat"], s["lng"], "bus_stop")
            dist = self._hav(dest_lat, dest_lng, s["lat"], s["lng"])
            if dist <= walk_to_dest_dist:
                self._add_edge(nid, dst_id, "walk", dist, instructions=f"Walk to {dest_name}")
                dest_nodes.append(nid)

        for s in dst_metro:
            nid = f"dest_metro_{s['name']}"
            self._add_node(nid, s["name"], s["lat"], s["lng"], "metro_station")
            dist = self._hav(dest_lat, dest_lng, s["lat"], s["lng"])
            if dist <= max(METRO_TO_DEST_WALK_KM, walk_to_dest_dist):
                self._add_edge(nid, dst_id, "walk", dist, instructions=f"Walk to {dest_name}")
                dest_nodes.append(nid)

        self._connect_nearby_stops(source_nodes, dest_nodes, walk_max=LONG_WALK_KM)
        self._add_bus_edges(source_nodes, dest_nodes, group_size, budget)
        self._add_metro_edges(source_nodes, dest_nodes, group_size, budget)

        for nid in list(self.nodes.keys()):
            if nid in (src_id, dst_id):
                continue
            n = self.nodes[nid]
            to_dest = self._hav(n.lat, n.lng, dest_lat, dest_lng)
            walk_limit = max(METRO_TO_DEST_WALK_KM, walk_to_dest_dist) if n.type == "metro_station" else walk_to_dest_dist
            if to_dest <= walk_limit:
                self._add_edge(nid, dst_id, "walk", to_dest,
                              instructions=f"Walk {to_dest*1000:.0f}m to {dest_name}")

    def _connect_nearby_stops(self, source_nodes: List[str], dest_nodes: List[str], walk_max: float = None):
        if walk_max is None:
            walk_max = TRANSFER_WALK_KM
        all_nodes = list(set(source_nodes + dest_nodes))
        for i in range(len(all_nodes)):
            for j in range(i + 1, len(all_nodes)):
                n1 = self.nodes[all_nodes[i]]
                n2 = self.nodes[all_nodes[j]]
                dist = self._hav(n1.lat, n1.lng, n2.lat, n2.lng)
                if 0.05 < dist <= walk_max:
                    self._add_edge(all_nodes[i], all_nodes[j], "walk", dist,
                                  instructions=f"Walk {dist*1000:.0f}m to {n2.name}")

    def _add_bus_edges(self, source_nodes: List[str], dest_nodes: List[str],
                        group_size: int, budget: float):
        for src_id in source_nodes:
            src = self.nodes[src_id]
            dist_src_to_dest = self._hav(src.lat, src.lng, self.dest_lat, self.dest_lng)

            if dist_src_to_dest <= MAX_WALK_KM:
                continue

            routes = gtfs_validator.get_routes_at_stop(src.name)
            route_numbers = []
            for r in routes:
                if isinstance(r, dict):
                    rn = r.get("route_number", "")
                else:
                    rn = str(r)
                if rn and rn not in route_numbers:
                    route_numbers.append(rn)

            if not route_numbers:
                buses = gtfs_validator.get_buses_at_stop(src.name)
                route_numbers = list(buses.keys())[:20]

            for rn in route_numbers[:15]:
                shape = gtfs_validator.get_shape_path(rn)
                if not shape or len(shape) < 2:
                    continue

                stops_ahead = gtfs_validator.get_stops_on_route(rn, src.lat, src.lng,
                                                                 self.dest_lat, self.dest_lng, max_stops=10)
                if not stops_ahead:
                    continue

                valid_destinations = []
                for sd in stops_ahead:
                    stop_name = sd["stop_name"]
                    stop_lat = sd["lat"]
                    stop_lng = sd["lng"]
                    stop_dist_to_dest = self._hav(stop_lat, stop_lng, self.dest_lat, self.dest_lng)

                    improvement = dist_src_to_dest - stop_dist_to_dest
                    if improvement < 0.5:
                        continue

                    transit_dist = self._hav(src.lat, src.lng, stop_lat, stop_lng)
                    if transit_dist < 0.3:
                        continue

                    departure = gtfs_validator.get_next_departure(rn, src.name)
                    if not departure:
                        continue

                    valid_destinations.append((stop_name, stop_lat, stop_lng, stop_dist_to_dest,
                                               transit_dist, improvement, departure))

                if not valid_destinations:
                    continue

                best_dest = max(valid_destinations, key=lambda x: x[5])
                stop_name, stop_lat, stop_lng, stop_dist_to_dest, transit_dist, improvement, departure = best_dest

                fare_pp = max(6, round(db.get_bmtc_ordinary_fare(transit_dist) or 6))
                total_fare = fare_pp * group_size
                if budget and total_fare > budget:
                    continue

                polyline = gtfs_validator.get_shape_between(src.name, stop_name) or shape

                existing = None
                for nid, n in self.nodes.items():
                    if n.type == "bus_stop" and (stop_name.lower() in n.name.lower() or n.name.lower() in stop_name.lower()):
                        existing = nid
                        break

                if existing:
                    target_id = existing
                else:
                    target_id = f"bus_{stop_name}"
                    self._add_node(target_id, stop_name, stop_lat, stop_lng, "bus_stop")

                self._add_edge(src_id, target_id, "bus", transit_dist, total_fare,
                              polyline=polyline, route_number=rn,
                              boarding_stop=src.name, alighting_stop=stop_name,
                              departure_time=departure,
                              instructions=f"Board bus {rn} from {src.name}")

                walk_to_dest = self._hav(stop_lat, stop_lng, self.dest_lat, self.dest_lng)
                if walk_to_dest <= LONG_WALK_KM:
                    self._add_edge(target_id, self.dest_id, "walk", walk_to_dest,
                                  instructions=f"Walk {walk_to_dest*1000:.0f}m to destination")

                for dn_id in dest_nodes:
                    dn = self.nodes[dn_id]
                    wd = self._hav(stop_lat, stop_lng, dn.lat, dn.lng)
                    if 0.05 < wd <= LONG_WALK_KM:
                        self._add_edge(target_id, dn_id, "walk", wd,
                                      instructions=f"Walk {wd*1000:.0f}m to {dn.name}")

                for other_id in list(self.nodes.keys()):
                    if other_id in (src_id, target_id, self.source_id, self.dest_id):
                        continue
                    other = self.nodes[other_id]
                    if other.type not in ("bus_stop", "metro_station"):
                        continue
                    wd = self._hav(stop_lat, stop_lng, other.lat, other.lng)
                    if 0.05 < wd <= TRANSFER_WALK_KM:
                        self._add_edge(target_id, other_id, "walk", wd,
                                      instructions=f"Walk to {other.name}")

    def _add_metro_edges(self, source_nodes: List[str], dest_nodes: List[str],
                          group_size: int, budget: float):
        for src_id in source_nodes:
            src = self.nodes[src_id]
            if src.type != "metro_station":
                continue

            station_line = None
            for s in db.metro_stations:
                if s["name"].lower() == src.name.lower():
                    station_line = s.get("line")
                    break
            if not station_line or station_line not in db.metro_lines:
                continue

            line_stops = db.metro_lines[station_line]
            src_seq = None
            for s in line_stops:
                if s["name"].lower() == src.name.lower():
                    src_seq = s["sequence"]
                    break
            if src_seq is None:
                continue

            src_to_dest = self._hav(src.lat, src.lng, self.dest_lat, self.dest_lng)
            candidates = []
            for s in line_stops:
                if s["sequence"] <= src_seq:
                    continue
                s_dist = self._hav(s["lat"], s["lng"], self.dest_lat, self.dest_lng)
                improvement = src_to_dest - s_dist
                if improvement > 0.5:
                    candidates.append((s, s_dist, improvement))

            if not candidates:
                continue

            candidates.sort(key=lambda x: x[1])
            best = candidates[0]
            best_stop, best_dist, best_improvement = best

            metro_dist = self._hav(src.lat, src.lng, best_stop["lat"], best_stop["lng"])
            if metro_dist < 0.5:
                continue

            fare_pp = round(db.get_metro_fare(metro_dist) or 15)
            total_fare = fare_pp * group_size
            if budget and total_fare > budget:
                continue

            metro_path = db.get_metro_line_path(src.name, best_stop["name"])
            if not metro_path:
                continue

            target_id = f"dest_metro_{best_stop['name']}"
            self._add_node(target_id, best_stop["name"], best_stop["lat"], best_stop["lng"], "metro_station")

            self._add_edge(src_id, target_id, "metro", metro_dist, total_fare,
                          polyline=metro_path, route_number=station_line,
                          boarding_stop=src.name, alighting_stop=best_stop["name"],
                          instructions=f"Take {station_line} from {src.name} to {best_stop['name']}")

            walk_to_dest = self._hav(best_stop["lat"], best_stop["lng"], self.dest_lat, self.dest_lng)
            if walk_to_dest <= METRO_TO_DEST_WALK_KM:
                self._add_edge(target_id, self.dest_id, "walk", walk_to_dest,
                              instructions=f"Walk {walk_to_dest*1000:.0f}m to destination")

            for dn_id in dest_nodes:
                dn = self.nodes[dn_id]
                wd = self._hav(best_stop["lat"], best_stop["lng"], dn.lat, dn.lng)
                if 0.05 < wd <= TRANSFER_WALK_KM:
                    self._add_edge(target_id, dn_id, "walk", wd,
                                  instructions=f"Walk to {dn.name}")

    def validate_route(self, path: List[str], edge_used: Dict[str, _Edge]) -> Tuple[bool, str]:
        if len(path) < 2:
            return False, "Path too short"

        prev_lat, prev_lng = self.source_lat, self.source_lng
        total_distance_from_dest = self.direct_distance_km
        min_distance_from_dest = total_distance_from_dest
        segments = []

        for i in range(len(path) - 1):
            edge = edge_used.get(path[i + 1])
            if not edge:
                continue
            from_node = self.nodes.get(edge.from_id)
            to_node = self.nodes.get(edge.to_id)
            if not from_node or not to_node:
                continue

            segments.append(edge)

            current_dist_to_dest = self._hav(to_node.lat, to_node.lng, self.dest_lat, self.dest_lng)

            if edge.mode == "walk" and edge.distance_km > LONG_WALK_KM:
                return False, f"Walk segment {edge.distance_km*1000:.0f}m exceeds {LONG_WALK_KM*1000:.0f}m limit"
            if edge.mode == "walk":
                pass

            if edge.mode == "bus":
                is_toward = current_dist_to_dest < min_distance_from_dest - 0.2
                if not is_toward:
                    return False, f"Route moves away from destination at {edge.boarding_stop}"

            min_distance_from_dest = min(min_distance_from_dest, current_dist_to_dest)

        return True, "Route validated"

    def dijkstra(self, weight_key: str = "cost") -> Optional[Tuple[List[str], float, dict]]:
        src_id = self.source_id
        dst_id = self.dest_id

        if src_id not in self.nodes or dst_id not in self.nodes:
            return None

        distances = {nid: float("inf") for nid in self.nodes}
        previous = {nid: None for nid in self.nodes}
        edge_used = {nid: None for nid in self.nodes}
        distances[src_id] = 0

        pq = [(0, src_id)]
        visited = set()

        while pq:
            curr_dist, curr_id = heapq.heappop(pq)
            if curr_id in visited:
                continue
            visited.add(curr_id)

            if curr_id == dst_id:
                break

            if curr_dist > distances.get(curr_id, float("inf")):
                continue

            for edge in self.edges.get(curr_id, []):
                neighbor_id = edge.to_id
                if neighbor_id in visited:
                    continue
                weight = getattr(edge, weight_key, edge.cost)
                new_dist = curr_dist + weight
                if new_dist < distances.get(neighbor_id, float("inf")):
                    distances[neighbor_id] = new_dist
                    previous[neighbor_id] = curr_id
                    edge_used[neighbor_id] = edge
                    heapq.heappush(pq, (new_dist, neighbor_id))

        if previous.get(dst_id) is None:
            return None

        path = []
        current = dst_id
        while current is not None:
            path.append(current)
            current = previous.get(current)
        path.reverse()

        return path, distances[dst_id], edge_used

    def has_direct_bus(self, from_stop: str, to_stop: str) -> bool:
        routes = gtfs_validator.find_routes_between(from_stop, to_stop)
        return len(routes) > 0

    def path_to_route(self, path: List[str], edge_used: Dict[str, _Edge], group_size: int = 1) -> Optional[dict]:
        valid, msg = self.validate_route(path, edge_used)
        if not valid:
            return None

        segments = []
        total_fare = 0.0
        total_duration = 0.0
        total_distance = 0.0
        total_walking = 0.0
        total_waiting = 0.0
        transfers = 0
        current_minute = 0
        walk_merge = None

        for i in range(len(path) - 1):
            edge = edge_used.get(path[i + 1])
            if not edge:
                continue

            from_node = self.nodes.get(edge.from_id)
            to_node = self.nodes.get(edge.to_id)
            if not from_node or not to_node:
                continue

            if edge.mode == "walk":
                if walk_merge is None:
                    walk_merge = {
                        "from_name": from_node.name,
                        "from_lat": from_node.lat,
                        "from_lng": from_node.lng,
                        "to_name": to_node.name,
                        "to_lat": to_node.lat,
                        "to_lng": to_node.lng,
                        "distance_km": edge.distance_km,
                        "duration_minutes": edge.duration_minutes,
                    }
                else:
                    walk_merge["to_name"] = to_node.name
                    walk_merge["to_lat"] = to_node.lat
                    walk_merge["to_lng"] = to_node.lng
                    walk_merge["distance_km"] += edge.distance_km
                    walk_merge["duration_minutes"] += edge.duration_minutes
                total_walking += edge.distance_km
                current_minute += edge.duration_minutes
                continue

            if walk_merge is not None:
                dep_h = int(current_minute // 60)
                dep_m = int(current_minute % 60)
                arr_minute = current_minute + walk_merge["duration_minutes"]
                arr_h = int(arr_minute) // 60
                arr_m = int(arr_minute) % 60
                segments.append({
                    "type": "walk",
                    "from_name": walk_merge["from_name"],
                    "to_name": walk_merge["to_name"],
                    "from_lat": walk_merge["from_lat"],
                    "from_lng": walk_merge["from_lng"],
                    "to_lat": walk_merge["to_lat"],
                    "to_lng": walk_merge["to_lng"],
                    "distance_km": round(walk_merge["distance_km"], 3),
                    "duration_minutes": round(walk_merge["duration_minutes"], 1),
                    "fare": 0,
                    "departure_time": f"{dep_h:02d}:{dep_m:02d}",
                    "arrival_time": f"{arr_h % 24:02d}:{arr_m:02d}",
                    "polyline": self._generate_walk_polyline(
                        walk_merge["from_lat"], walk_merge["from_lng"],
                        walk_merge["to_lat"], walk_merge["to_lng"]),
                    "route_number": None,
                    "boarding_stop": None,
                    "alighting_stop": None,
                    "instructions": f"Walk {walk_merge['distance_km']*1000:.0f}m to {walk_merge['to_name']}",
                    "intermediate_stops": [],
                })
                total_duration += walk_merge["duration_minutes"]
                total_distance += walk_merge["distance_km"]
                walk_merge = None

            dep_h = int(current_minute // 60)
            dep_m = int(current_minute % 60)
            arr_minute = current_minute + edge.duration_minutes
            arr_h = int(arr_minute) // 60
            arr_m = int(arr_minute) % 60

            segments.append({
                "type": edge.mode,
                "from_name": from_node.name,
                "to_name": to_node.name,
                "from_lat": from_node.lat,
                "from_lng": from_node.lng,
                "to_lat": to_node.lat,
                "to_lng": to_node.lng,
                "distance_km": edge.distance_km,
                "duration_minutes": edge.duration_minutes,
                "fare": edge.fare,
                "departure_time": f"{dep_h:02d}:{dep_m:02d}",
                "arrival_time": f"{arr_h % 24:02d}:{arr_m:02d}",
                "polyline": edge.polyline if edge.mode != "walk" else self._generate_walk_polyline(
                    from_node.lat, from_node.lng, to_node.lat, to_node.lng),
                "route_number": edge.route_number,
                "boarding_stop": edge.boarding_stop,
                "alighting_stop": edge.alighting_stop,
                "instructions": edge.instructions,
                "intermediate_stops": [],
            })

            total_fare += edge.fare
            total_duration += edge.duration_minutes
            total_distance += edge.distance_km
            if edge.mode in ("bus", "metro", "train"):
                transfers += 1
                total_waiting += 5 if edge.mode == "bus" else 3

            current_minute = arr_minute

        if walk_merge is not None:
            dep_h = int(current_minute // 60)
            dep_m = int(current_minute % 60)
            arr_minute = current_minute + walk_merge["duration_minutes"]
            arr_h = int(arr_minute) // 60
            arr_m = int(arr_minute) % 60
            segments.append({
                "type": "walk",
                "from_name": walk_merge["from_name"],
                "to_name": walk_merge["to_name"],
                "from_lat": walk_merge["from_lat"],
                "from_lng": walk_merge["from_lng"],
                "to_lat": walk_merge["to_lat"],
                "to_lng": walk_merge["to_lng"],
                "distance_km": round(walk_merge["distance_km"], 3),
                "duration_minutes": round(walk_merge["duration_minutes"], 1),
                "fare": 0,
                "departure_time": f"{dep_h:02d}:{dep_m:02d}",
                "arrival_time": f"{arr_h % 24:02d}:{arr_m:02d}",
                "polyline": self._generate_walk_polyline(
                    walk_merge["from_lat"], walk_merge["from_lng"],
                    walk_merge["to_lat"], walk_merge["to_lng"]),
                "route_number": None,
                "boarding_stop": None,
                "alighting_stop": None,
                "instructions": f"Walk {walk_merge['distance_km']*1000:.0f}m to {walk_merge['to_name']}",
                "intermediate_stops": [],
            })
            total_duration += walk_merge["duration_minutes"]
            total_distance += walk_merge["distance_km"]

        if transfers > 0:
            transfers -= 1

        return {
            "segments": segments,
            "summary": {
                "total_fare": round(total_fare, 2),
                "total_duration_minutes": round(total_duration),
                "total_distance_km": round(total_distance, 2),
                "total_walking_km": round(total_walking, 2),
                "total_waiting_minutes": round(total_waiting),
                "transfers": transfers,
                "gtfs_validated": True,
            }
        }

    def _generate_walk_polyline(self, from_lat: float, from_lng: float,
                                 to_lat: float, to_lng: float) -> List[List[float]]:
        steps = max(3, int(self._hav(from_lat, from_lng, to_lat, to_lng) / 0.05))
        return [[from_lat + (to_lat - from_lat) * i / steps,
                 from_lng + (to_lng - from_lng) * i / steps] for i in range(steps + 1)]

    def compute_scores(self, route: dict) -> dict:
        s = route["summary"]
        segments = route["segments"]

        fare_score = max(0, 100 - min(s["total_fare"] / 2, 100))
        dur_score = max(0, 100 - min(s["total_duration_minutes"] * 1.5, 100))
        walk_ratio = s["total_walking_km"] / max(s["total_distance_km"], 0.1)
        walk_score = max(0, 100 - min(walk_ratio * 150, 100))
        transfer_score = max(0, 100 - s["transfers"] * 25)

        overall = max(0, min(100,
            fare_score * 0.15 +
            dur_score * 0.35 +
            walk_score * 0.25 +
            transfer_score * 0.25
        ))

        return {
            "overall": round(overall, 1),
            "time_efficiency": round(dur_score, 1),
            "cost_efficiency": round(fare_score, 1),
            "walking_preference": round(walk_score, 1),
            "transfer_comfort": round(transfer_score, 1),
        }

    def validate_route_quality(self, route: dict) -> Tuple[bool, str]:
        s = route["summary"]
        segments = route["segments"]

        for seg in segments:
            if seg["type"] == "walk" and seg["distance_km"] > LONG_WALK_KM * 2:
                return False, f"Walk of {seg['distance_km']*1000:.0f}m exceeds limit"

        for i in range(1, len(segments)):
            seg = segments[i]
            prev = segments[i - 1]
            prev_dist = self._hav(prev["to_lat"], prev["to_lng"], self.dest_lat, self.dest_lng)
            curr_dist = self._hav(seg["to_lat"], seg["to_lng"], self.dest_lat, self.dest_lng)
            if curr_dist > prev_dist + 0.3 and seg["type"] not in ("walk",):
                return False, f"Route detours away from destination at segment {i}"

        haversine_ratio = s["total_distance_km"] / max(self.direct_distance_km, 0.1)
        if haversine_ratio > 3.0:
            return False, f"Route is {haversine_ratio:.1f}x direct distance"

        return True, "Route quality OK"
