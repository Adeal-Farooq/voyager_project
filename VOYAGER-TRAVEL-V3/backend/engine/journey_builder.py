import math, asyncio
from typing import List, Dict, Tuple, Optional, Any
from dataclasses import dataclass, field
from datetime import datetime
from backend.core.database import db
from backend.engine.gtfs_validator_v2 import gtfs_validator_v2, _hav, _time_to_seconds, _now_seconds
from backend.engine.walking_router import walking_router
from backend.services.gtfs_service import gtfs_loader

WALK_SPEED = 5.0
BUS_SPEED = 18.0
MAX_WALK_KM = 0.8
TRANSFER_WALK_KM = 2.0
FINAL_WALK_KM = 2.0
MAX_JOURNEYS = 50
MAX_TRANSFERS = 2

@dataclass
class NearbyStop:
    name: str
    lat: float
    lng: float
    distance_km: float
    walk_duration_min: float
    walk_polyline: List[List[float]]
    walk_instructions: str
    walk_source: str = "interpolated"

@dataclass
class BusOption:
    route_number: str
    boarding_stop: str
    alighting_stop: str
    alighting_lat: float
    alighting_lng: float
    transit_distance_km: float
    transit_duration_min: float
    dist_to_dest_km: float
    fare: float
    next_departure: str
    departure_times: List[str]
    intermediate_stops: List[Dict]
    total_stops_on_route: int
    stop_sequence_index: int
    polyline: List[List[float]]
    improvement_km: float
    score: float = 0.0
    confidence: float = 0.0

@dataclass
class Journey:
    category: str
    score: float
    confidence: float
    total_fare: float
    total_duration_minutes: float
    total_distance_km: float
    total_walking_km: float
    total_waiting_minutes: float
    transfers: int
    segments: List[Dict]
    labels: List[str] = field(default_factory=list)

class JourneyBuilder:
    def __init__(self):
        from backend.services.gtfs_service import gtfs_loader
        gtfs_loader.load()

    async def find_nearby_stops(self, lat: float, lng: float,
                                 radius_km: float = MAX_WALK_KM) -> List[NearbyStop]:
        bus_stops = db.find_nearby_bus_stops(lat, lng, radius_km) or []
        all_stops = []
        seen = set()
        walk_tasks = []
        stop_data = []

        for s in bus_stops:
            key = (round(s["lat"], 4), round(s["lng"], 4))
            if key in seen:
                continue
            seen.add(key)
            dist = _hav(lat, lng, s["lat"], s["lng"])
            if dist > radius_km:
                continue
            stop_data.append((s["name"], s["lat"], s["lng"], dist))
            walk_tasks.append(walking_router.get_walking_path(lat, lng, s["lat"], s["lng"]))

        walk_results = await asyncio.gather(*walk_tasks) if walk_tasks else []

        for (name, slat, slng, dist), walk_result in zip(stop_data, walk_results):
            if walk_result:
                all_stops.append(NearbyStop(
                    name=name, lat=slat, lng=slng,
                    distance_km=walk_result["distance_km"],
                    walk_duration_min=walk_result["duration_minutes"],
                    walk_polyline=walk_result["polyline"],
                    walk_instructions=walk_result["instructions"],
                    walk_source=walk_result.get("source", "interpolated"),
                ))
            else:
                walk_dur = (dist / WALK_SPEED) * 60
                poly = self._interpolate_path(lat, lng, slat, slng)
                all_stops.append(NearbyStop(
                    name=name, lat=slat, lng=slng,
                    distance_km=round(dist, 3),
                    walk_duration_min=round(walk_dur, 1),
                    walk_polyline=poly,
                    walk_instructions=f"Walk {dist*1000:.0f}m to {name}",
                    walk_source="interpolated",
                ))

        all_stops.sort(key=lambda x: x.distance_km)
        return all_stops[:12]

    async def find_buses_at_stop(self, stop_name: str, stop_lat: float, stop_lng: float,
                                   dest_lat: float, dest_lng: float) -> List[BusOption]:
        buses = gtfs_validator_v2.find_buses_heading_toward_dest(stop_name, dest_lat, dest_lng, 30)

        result = []
        for b in buses:
            bus = BusOption(
                route_number=b["route_number"],
                boarding_stop=b["boarding_stop"],
                alighting_stop=b["alighting_stop"],
                alighting_lat=b["alighting_lat"],
                alighting_lng=b["alighting_lng"],
                transit_distance_km=b["transit_distance_km"],
                transit_duration_min=b["transit_duration_min"],
                dist_to_dest_km=b["dist_to_dest_km"],
                fare=b["fare"],
                next_departure=b["next_departure"],
                departure_times=b["departure_times"],
                intermediate_stops=b["intermediate_stops"],
                total_stops_on_route=b["total_stops_on_route"],
                stop_sequence_index=b["stop_sequence_index"],
                polyline=b["polyline"],
                improvement_km=b["improvement_km"],
            )
            bus.score = self._score_bus(bus, dest_lat, dest_lng)
            bus.confidence = self._compute_confidence(bus)
            result.append(bus)

        result.sort(key=lambda x: x.score, reverse=True)
        return result[:20]

    async def find_transfer_buses(self, from_stop_name: str, from_lat: float, from_lng: float,
                                    dest_lat: float, dest_lng: float,
                                    exclude_routes: set = None) -> List[BusOption]:
        exclude_routes = exclude_routes or set()
        buses = gtfs_validator_v2.find_buses_heading_toward_dest(from_stop_name, dest_lat, dest_lng, 30)
        filtered = [b for b in buses if b["route_number"] not in exclude_routes]
        result = []
        for b in filtered[:5]:
            bus = BusOption(
                route_number=b["route_number"],
                boarding_stop=b["boarding_stop"],
                alighting_stop=b["alighting_stop"],
                alighting_lat=b["alighting_lat"],
                alighting_lng=b["alighting_lng"],
                transit_distance_km=b["transit_distance_km"],
                transit_duration_min=b["transit_duration_min"],
                dist_to_dest_km=b["dist_to_dest_km"],
                fare=b["fare"],
                next_departure=b["next_departure"],
                departure_times=b["departure_times"],
                intermediate_stops=b["intermediate_stops"],
                total_stops_on_route=b["total_stops_on_route"],
                stop_sequence_index=b["stop_sequence_index"],
                polyline=b["polyline"],
                improvement_km=b["improvement_km"],
            )
            bus.score = self._score_bus(bus, dest_lat, dest_lng)
            bus.confidence = self._compute_confidence(bus)
            result.append(bus)
        result.sort(key=lambda x: x.score, reverse=True)
        return result[:3]

    async def build_complete_journey(self, source_lat: float, source_lng: float,
                                       source_name: str, dest_lat: float, dest_lng: float,
                                       dest_name: str, boarding_stop: NearbyStop,
                                       bus_option: BusOption, group_size: int = 1) -> Optional[Journey]:
        now_sec = _now_seconds()
        dep_sec = _time_to_seconds(bus_option.next_departure)

        wait_minutes = max(0, (dep_sec - now_sec) / 60)

        segments = []
        start_time = now_sec

        walk1_arrival = start_time + int(boarding_stop.walk_duration_min * 60)
        walk1_h = (start_time // 3600) % 24
        walk1_m = (start_time % 3600) // 60
        walk1_arr_h = (walk1_arrival // 3600) % 24
        walk1_arr_m = (walk1_arrival % 3600) // 60

        segments.append({
            "type": "walk",
            "sub_type": "to_stop",
            "from_name": source_name,
            "to_name": boarding_stop.name,
            "from_lat": source_lat,
            "from_lng": source_lng,
            "to_lat": boarding_stop.lat,
            "to_lng": boarding_stop.lng,
            "distance_km": boarding_stop.distance_km,
            "duration_minutes": boarding_stop.walk_duration_min,
            "fare": 0,
            "departure_time": f"{walk1_h:02d}:{walk1_m:02d}",
            "arrival_time": f"{walk1_arr_h:02d}:{walk1_arr_m:02d}",
            "polyline": boarding_stop.walk_polyline,
            "route_number": None,
            "boarding_stop": None,
            "alighting_stop": None,
            "instructions": boarding_stop.walk_instructions,
            "intermediate_stops": [],
            "is_active": False,
        })

        bus_dep_sec = max(dep_sec, walk1_arrival)
        bus_dep_h = (bus_dep_sec // 3600) % 24
        bus_dep_m = (bus_dep_sec % 3600) // 60
        bus_arr_sec = bus_dep_sec + int(bus_option.transit_duration_min * 60)
        bus_arr_h = (bus_arr_sec // 3600) % 24
        bus_arr_m = (bus_arr_sec % 3600) // 60

        segments.append({
            "type": "bus",
            "sub_type": "transit",
            "from_name": boarding_stop.name,
            "to_name": bus_option.alighting_stop,
            "from_lat": boarding_stop.lat,
            "from_lng": boarding_stop.lng,
            "to_lat": bus_option.alighting_lat,
            "to_lng": bus_option.alighting_lng,
            "distance_km": bus_option.transit_distance_km,
            "duration_minutes": bus_option.transit_duration_min,
            "fare": bus_option.fare * group_size,
            "departure_time": f"{bus_dep_h:02d}:{bus_dep_m:02d}",
            "arrival_time": f"{bus_arr_h:02d}:{bus_arr_m:02d}",
            "polyline": bus_option.polyline,
            "route_number": bus_option.route_number,
            "boarding_stop": boarding_stop.name,
            "alighting_stop": bus_option.alighting_stop,
            "instructions": f"Board bus {bus_option.route_number} from {boarding_stop.name}",
            "intermediate_stops": bus_option.intermediate_stops,
            "total_stops_on_route": bus_option.total_stops_on_route,
            "stop_sequence_index": bus_option.stop_sequence_index,
            "is_active": False,
        })

        walk2_start = bus_arr_sec
        dist_to_dest = _hav(bus_option.alighting_lat, bus_option.alighting_lng, dest_lat, dest_lng)
        transfers = 0
        total_fare = bus_option.fare * group_size
        total_duration = boarding_stop.walk_duration_min + wait_minutes + bus_option.transit_duration_min
        total_distance = boarding_stop.distance_km + bus_option.transit_distance_km
        total_walking = boarding_stop.distance_km

        if dist_to_dest <= FINAL_WALK_KM:
            dest_walk = await walking_router.get_walking_path(
                bus_option.alighting_lat, bus_option.alighting_lng, dest_lat, dest_lng
            )
            if not dest_walk:
                return None

            walk2_arrival = walk2_start + int(dest_walk["duration_minutes"] * 60)
            walk2_h = (walk2_start // 3600) % 24
            walk2_m = (walk2_start % 3600) // 60
            walk2_arr_h = (walk2_arrival // 3600) % 24
            walk2_arr_m = (walk2_arrival % 3600) // 60

            segments.append({
                "type": "walk",
                "sub_type": "to_destination",
                "from_name": bus_option.alighting_stop,
                "to_name": dest_name,
                "from_lat": bus_option.alighting_lat,
                "from_lng": bus_option.alighting_lng,
                "to_lat": dest_lat,
                "to_lng": dest_lng,
                "distance_km": dest_walk["distance_km"],
                "duration_minutes": dest_walk["duration_minutes"],
                "fare": 0,
                "departure_time": f"{walk2_h:02d}:{walk2_m:02d}",
                "arrival_time": f"{walk2_arr_h:02d}:{walk2_arr_m:02d}",
                "polyline": dest_walk["polyline"],
                "route_number": None,
                "boarding_stop": None,
                "alighting_stop": None,
                "instructions": dest_walk.get("instructions", f"Walk {dest_walk['distance_km']*1000:.0f}m to {dest_name}"),
                "intermediate_stops": [],
                "is_active": False,
            })

            total_duration += dest_walk["duration_minutes"]
            total_distance += dest_walk["distance_km"]
            total_walking += dest_walk["distance_km"]
        else:
            transfer_buses = await self.find_transfer_buses(
                bus_option.alighting_stop,
                bus_option.alighting_lat, bus_option.alighting_lng,
                dest_lat, dest_lng,
                exclude_routes={bus_option.route_number},
            )

            if transfer_buses:
                walk_to_transfer = await walking_router.get_walking_path(
                    bus_option.alighting_lat, bus_option.alighting_lng,
                    transfer_buses[0].boarding_stop["lat"] if isinstance(transfer_buses[0].boarding_stop, dict) else transfer_buses[0].alighting_lat,
                    transfer_buses[0].boarding_stop["lng"] if isinstance(transfer_buses[0].boarding_stop, dict) else transfer_buses[0].alighting_lng,
                )
            else:
                walk_to_transfer = None

            if not walk_to_transfer or walk_to_transfer["distance_km"] > TRANSFER_WALK_KM:
                dest_walk = await walking_router.get_walking_path(
                    bus_option.alighting_lat, bus_option.alighting_lng, dest_lat, dest_lng
                )
                if not dest_walk:
                    return None
                walk2_arrival = walk2_start + int(dest_walk["duration_minutes"] * 60)
                walk2_h = (walk2_start // 3600) % 24
                walk2_m = (walk2_start % 3600) // 60
                walk2_arr_h = (walk2_arrival // 3600) % 24
                walk2_arr_m = (walk2_arrival % 3600) // 60
                segments.append({
                    "type": "walk",
                    "sub_type": "to_destination",
                    "from_name": bus_option.alighting_stop,
                    "to_name": dest_name,
                    "from_lat": bus_option.alighting_lat,
                    "from_lng": bus_option.alighting_lng,
                    "to_lat": dest_lat,
                    "to_lng": dest_lng,
                    "distance_km": dest_walk["distance_km"],
                    "duration_minutes": dest_walk["duration_minutes"],
                    "fare": 0,
                    "departure_time": f"{walk2_h:02d}:{walk2_m:02d}",
                    "arrival_time": f"{walk2_arr_h:02d}:{walk2_arr_m:02d}",
                    "polyline": dest_walk["polyline"],
                    "route_number": None,
                    "boarding_stop": None,
                    "alighting_stop": None,
                    "instructions": dest_walk.get("instructions", f"Walk {dest_walk['distance_km']*1000:.0f}m to {dest_name}"),
                    "intermediate_stops": [],
                    "is_active": False,
                })
                total_duration += dest_walk["duration_minutes"]
                total_distance += dest_walk["distance_km"]
                total_walking += dest_walk["distance_km"]
            else:
                tb = transfer_buses[0]
                transfers = 1
                tb_dep_sec = _time_to_seconds(tb.next_departure)
                tb_dep_sec = max(tb_dep_sec, walk2_start + int(walk_to_transfer["duration_minutes"] * 60))

                walk2_arrival = walk2_start + int(walk_to_transfer["duration_minutes"] * 60)
                walk2_h = (walk2_start // 3600) % 24
                walk2_m = (walk2_start % 3600) // 60
                walk2_arr_h = (walk2_arrival // 3600) % 24
                walk2_arr_m = (walk2_arrival % 3600) // 60

                segments.append({
                    "type": "walk",
                    "sub_type": "transfer",
                    "from_name": bus_option.alighting_stop,
                    "to_name": tb.boarding_stop,
                    "from_lat": bus_option.alighting_lat,
                    "from_lng": bus_option.alighting_lng,
                    "to_lat": tb.alighting_lat,
                    "to_lng": tb.alighting_lng,
                    "distance_km": walk_to_transfer["distance_km"],
                    "duration_minutes": walk_to_transfer["duration_minutes"],
                    "fare": 0,
                    "departure_time": f"{walk2_h:02d}:{walk2_m:02d}",
                    "arrival_time": f"{walk2_arr_h:02d}:{walk2_arr_m:02d}",
                    "polyline": walk_to_transfer["polyline"],
                    "route_number": None,
                    "boarding_stop": None,
                    "alighting_stop": None,
                    "instructions": walk_to_transfer.get("instructions", f"Walk {walk_to_transfer['distance_km']*1000:.0f}m to {tb.boarding_stop}"),
                    "intermediate_stops": [],
                    "is_active": False,
                })

                tb_dep_h = (tb_dep_sec // 3600) % 24
                tb_dep_m = (tb_dep_sec % 3600) // 60
                tb_arr_sec = tb_dep_sec + int(tb.transit_duration_min * 60)
                tb_arr_h = (tb_arr_sec // 3600) % 24
                tb_arr_m = (tb_arr_sec % 3600) // 60

                segments.append({
                    "type": "bus",
                    "sub_type": "transfer_bus",
                    "from_name": tb.boarding_stop,
                    "to_name": tb.alighting_stop,
                    "from_lat": tb.alighting_lat,
                    "from_lng": tb.alighting_lng,
                    "to_lat": tb.alighting_lat,
                    "to_lng": tb.alighting_lng,
                    "distance_km": tb.transit_distance_km,
                    "duration_minutes": tb.transit_duration_min,
                    "fare": tb.fare * group_size,
                    "departure_time": f"{tb_dep_h:02d}:{tb_dep_m:02d}",
                    "arrival_time": f"{tb_arr_h:02d}:{tb_arr_m:02d}",
                    "polyline": tb.polyline,
                    "route_number": tb.route_number,
                    "boarding_stop": tb.boarding_stop,
                    "alighting_stop": tb.alighting_stop,
                    "instructions": f"Board bus {tb.route_number} from {tb.boarding_stop}",
                    "intermediate_stops": tb.intermediate_stops,
                    "total_stops_on_route": tb.total_stops_on_route,
                    "stop_sequence_index": tb.stop_sequence_index,
                    "is_active": False,
                })

                total_fare += tb.fare * group_size
                total_duration += walk_to_transfer["duration_minutes"] + tb.transit_duration_min
                total_distance += walk_to_transfer["distance_km"] + tb.transit_distance_km
                total_walking += walk_to_transfer["distance_km"]

                final_dest_dist = _hav(tb.alighting_lat, tb.alighting_lng, dest_lat, dest_lng)
                if final_dest_dist > 0.05:
                    final_walk = await walking_router.get_walking_path(
                        tb.alighting_lat, tb.alighting_lng, dest_lat, dest_lng
                    )
                    if final_walk:
                        fw_start = tb_arr_sec
                        fw_arrival = fw_start + int(final_walk["duration_minutes"] * 60)
                        fw_h = (fw_start // 3600) % 24
                        fw_m = (fw_start % 3600) // 60
                        fw_arr_h = (fw_arrival // 3600) % 24
                        fw_arr_m = (fw_arrival % 3600) // 60
                        segments.append({
                            "type": "walk",
                            "sub_type": "to_destination",
                            "from_name": tb.alighting_stop,
                            "to_name": dest_name,
                            "from_lat": tb.alighting_lat,
                            "from_lng": tb.alighting_lng,
                            "to_lat": dest_lat,
                            "to_lng": dest_lng,
                            "distance_km": final_walk["distance_km"],
                            "duration_minutes": final_walk["duration_minutes"],
                            "fare": 0,
                            "departure_time": f"{fw_h:02d}:{fw_m:02d}",
                            "arrival_time": f"{fw_arr_h:02d}:{fw_arr_m:02d}",
                            "polyline": final_walk["polyline"],
                            "route_number": None,
                            "boarding_stop": None,
                            "alighting_stop": None,
                            "instructions": final_walk.get("instructions", f"Walk {final_walk['distance_km']*1000:.0f}m to {dest_name}"),
                            "intermediate_stops": [],
                            "is_active": False,
                        })
                        total_duration += final_walk["duration_minutes"]
                        total_distance += final_walk["distance_km"]
                        total_walking += final_walk["distance_km"]

        score = self._compute_journey_score(
            fare=total_fare,
            duration=total_duration,
            walking=total_walking,
            total_dist=total_distance,
            wait=wait_minutes,
            transfers=transfers,
            direct_dist=_hav(boarding_stop.lat, boarding_stop.lng, dest_lat, dest_lng),
        )

        journey = Journey(
            category="Best Route",
            score=round(score, 1),
            confidence=round(bus_option.confidence, 1),
            total_fare=round(total_fare, 2),
            total_duration_minutes=round(total_duration, 1),
            total_distance_km=round(total_distance, 3),
            total_walking_km=round(total_walking, 3),
            total_waiting_minutes=round(wait_minutes, 1),
            transfers=transfers,
            segments=segments,
            labels=[],
        )

        return journey

    def _score_bus(self, bus: BusOption, dest_lat: float, dest_lng: float) -> float:
        time_score = max(0, 100 - bus.transit_duration_min * 1.5)
        fare_score = max(0, 100 - bus.fare * 4)
        walk_score = max(0, 100 - min(bus.dist_to_dest_km * 100, 100))
        improvement_score = min(100, bus.improvement_km * 50)
        departure_score = self._score_departure(bus.next_departure)

        return (
            time_score * 0.25 +
            fare_score * 0.15 +
            walk_score * 0.20 +
            improvement_score * 0.25 +
            departure_score * 0.15
        )

    def _score_departure(self, departure: str) -> float:
        now_sec = _now_seconds()
        dep_sec = _time_to_seconds(departure)
        wait_mins = (dep_sec - now_sec) / 60
        if wait_mins <= 0:
            return 100
        if wait_mins <= 5:
            return 90
        if wait_mins <= 15:
            return 70
        if wait_mins <= 30:
            return 50
        if wait_mins <= 60:
            return 30
        return 10

    def _compute_confidence(self, bus: BusOption) -> float:
        has_shape = len(bus.polyline) >= 4
        has_intermediate = len(bus.intermediate_stops) > 0
        has_departures = len(bus.departure_times) > 0
        reasonable_dist = bus.transit_distance_km > 0.3
        good_improvement = bus.improvement_km > 0.3

        score = 0.0
        if has_shape:
            score += 30
        if has_intermediate:
            score += 20
        if has_departures:
            score += 20
        if reasonable_dist:
            score += 15
        if good_improvement:
            score += 15
        return score

    async def plan_all_journeys(self, source_lat: float, source_lng: float,
                                  dest_lat: float, dest_lng: float,
                                  source_name: str = None, dest_name: str = None,
                                  group_size: int = 1, budget: float = None) -> Dict[str, Any]:
        source_name = source_name or f"{source_lat:.4f},{source_lng:.4f}"
        dest_name = dest_name or f"{dest_lat:.4f},{dest_lng:.4f}"

        nearby_stops = await self.find_nearby_stops(source_lat, source_lng)
        direct_dist = _hav(source_lat, source_lng, dest_lat, dest_lng)

        all_journeys = []
        stop_details = []

        for stop in nearby_stops:
            buses = await self.find_buses_at_stop(stop.name, stop.lat, stop.lng, dest_lat, dest_lng)

            stop_info = {
                "name": stop.name,
                "lat": stop.lat,
                "lng": stop.lng,
                "distance_km": stop.distance_km,
                "walk_duration_min": stop.walk_duration_min,
                "walk_polyline": stop.walk_polyline,
                "walk_instructions": stop.walk_instructions,
                "walk_source": stop.walk_source,
                "total_buses_found": len(buses),
                "available_buses": [],
            }

            for bus in buses:
                journey = await self.build_complete_journey(
                    source_lat, source_lng, source_name,
                    dest_lat, dest_lng, dest_name,
                    stop, bus, group_size,
                )
                if not journey:
                    continue

                all_journeys.append(journey)

                stop_info["available_buses"].append({
                    "route_number": bus.route_number,
                    "next_departure": bus.next_departure,
                    "departure_times": bus.departure_times,
                    "alighting_stop": bus.alighting_stop,
                    "alighting_lat": bus.alighting_lat,
                    "alighting_lng": bus.alighting_lng,
                    "transit_distance_km": bus.transit_distance_km,
                    "transit_duration_min": bus.transit_duration_min,
                    "intermediate_stops": bus.intermediate_stops,
                    "total_stops": bus.total_stops_on_route,
                    "stop_index": bus.stop_sequence_index,
                    "fare": bus.fare * group_size,
                    "total_duration_minutes": journey.total_duration_minutes,
                    "score": bus.score,
                    "confidence": bus.confidence,
                    "improvement_km": bus.improvement_km,
                    "dist_to_dest_km": bus.dist_to_dest_km,
                    "polyline": bus.polyline,
                    "segments": journey.segments,
                })

            stop_details.append(stop_info)

        all_journeys.sort(key=lambda j: j.score, reverse=True)

        top_journeys = all_journeys[:MAX_JOURNEYS]

        categorized = self._categorize_journeys(top_journeys)

        journey_dicts = []
        for j in categorized:
            segs = []
            for s in j.segments:
                seg = dict(s)
                if "intermediate_stops" in seg and seg["intermediate_stops"]:
                    seg["intermediate_stops"] = [
                        {"name": is_["name"], "lat": is_["lat"], "lng": is_["lng"]}
                        for is_ in seg["intermediate_stops"]
                    ]
                segs.append(seg)
            journey_dicts.append({
                "category": j.category,
                "score": j.score,
                "confidence": j.confidence,
                "total_fare": j.total_fare,
                "total_duration_minutes": j.total_duration_minutes,
                "total_distance_km": j.total_distance_km,
                "total_walking_km": j.total_walking_km,
                "total_waiting_minutes": j.total_waiting_minutes,
                "transfers": j.transfers,
                "segments": segs,
            })

        return {
            "status": "success",
            "source": {"name": source_name, "lat": source_lat, "lng": source_lng},
            "destination": {"name": dest_name, "lat": dest_lat, "lng": dest_lng},
            "direct_distance_km": round(direct_dist, 2),
            "nearby_stops": stop_details,
            "journeys": journey_dicts,
            "total_journeys_generated": len(all_journeys),
            "total_journeys_returned": len(journey_dicts),
        }

    def _categorize_journeys(self, journeys: List[Journey]) -> List[Journey]:
        if not journeys:
            return []

        categorized = []
        seen_signatures = set()

        def sig(j):
            return str([(s["type"], s.get("route_number", ""), s.get("from_name", ""), s.get("to_name", "")) for s in j.segments])

        sorted_by_duration = sorted(journeys, key=lambda j: j.total_duration_minutes)
        sorted_by_fare = sorted(journeys, key=lambda j: j.total_fare)
        sorted_by_walk = sorted(journeys, key=lambda j: j.total_walking_km)
        sorted_by_transfer = sorted(journeys, key=lambda j: j.transfers)

        category_sources = [
            ("Best Route", journeys),
            ("Fastest", sorted_by_duration),
            ("Cheapest", sorted_by_fare),
            ("Least Walking", sorted_by_walk),
            ("Least Transfers", sorted_by_transfer),
        ]

        for cat_name, source in category_sources:
            for j in source:
                s = sig(j)
                if s not in seen_signatures:
                    seen_signatures.add(s)
                    j.category = cat_name
                    categorized.append(j)
                    break

        remaining = [j for j in journeys if sig(j) not in seen_signatures]
        for j in remaining[:3]:
            seen_signatures.add(sig(j))
            j.category = "Alternative"
            categorized.append(j)

        return categorized[:8]

    def _compute_journey_score(self, fare: float, duration: float, walking: float,
                                 total_dist: float, wait: float, transfers: int,
                                 direct_dist: float) -> float:
        ideal_duration = direct_dist / BUS_SPEED * 60 if direct_dist > 0 else duration
        fare_score = max(0, 100 - min(fare * 3, 100))
        dur_score = max(0, 100 - min((duration / max(ideal_duration, 1)) * 50 - 50, 100))
        walk_ratio = walking / max(total_dist, 0.1)
        walk_score = max(0, 100 - min(walk_ratio * 150, 100))
        wait_score = max(0, 100 - min(wait * 4, 100))
        transfer_score = max(0, 100 - transfers * 25)
        detour_ratio = total_dist / max(direct_dist, 0.1)
        detour_score = max(0, 100 - min((detour_ratio - 1) * 40, 100))

        overall = (
            fare_score * 0.12 +
            dur_score * 0.30 +
            walk_score * 0.18 +
            wait_score * 0.10 +
            transfer_score * 0.10 +
            detour_score * 0.20
        )
        return max(0, min(100, overall))

    def _interpolate_path(self, lat1, lng1, lat2, lng2, steps=8):
        return [[lat1 + (lat2 - lat1) * i / steps, lng1 + (lng2 - lng1) * i / steps] for i in range(steps + 1)]

journey_builder = JourneyBuilder()
