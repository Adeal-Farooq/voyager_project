import asyncio
from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional, List
from backend.engine.journey_builder import journey_builder, NearbyStop, BusOption
from backend.engine.walking_router import walking_router
from backend.engine.gtfs_validator_v2 import gtfs_validator_v2

router = APIRouter(prefix="/api/journey", tags=["Journey"])

class NearbyStopsRequest(BaseModel):
    source_lat: float
    source_lng: float
    radius_km: float = 0.8

class BusesAtStopRequest(BaseModel):
    stop_name: str
    stop_lat: float
    stop_lng: float
    dest_lat: float
    dest_lng: float

class BuildJourneyRequest(BaseModel):
    source_lat: float
    source_lng: float
    source_name: str = "Current Location"
    dest_lat: float
    dest_lng: float
    dest_name: str = "Destination"
    stop_name: str
    stop_lat: float
    stop_lng: float
    route_number: str
    departure_time: str
    group_size: int = 1

class PlanAllRequest(BaseModel):
    source_lat: float
    source_lng: float
    dest_lat: float
    dest_lng: float
    source_name: str = None
    dest_name: str = None
    group_size: int = 1
    budget: float = None

@router.post("/nearby-stops")
async def get_nearby_stops(req: NearbyStopsRequest):
    stops = await journey_builder.find_nearby_stops(
        req.source_lat, req.source_lng, req.radius_km
    )
    return {
        "status": "success",
        "source": {"lat": req.source_lat, "lng": req.source_lng},
        "stops": [
            {
                "name": s.name,
                "lat": s.lat,
                "lng": s.lng,
                "distance_km": s.distance_km,
                "walk_duration_min": s.walk_duration_min,
                "walk_polyline": s.walk_polyline,
                "walk_instructions": s.walk_instructions,
                "walk_source": s.walk_source,
            }
            for s in stops
        ],
        "total_stops": len(stops),
    }

@router.post("/buses-at-stop")
async def get_buses_at_stop(req: BusesAtStopRequest):
    buses = await journey_builder.find_buses_at_stop(
        req.stop_name, req.stop_lat, req.stop_lng,
        req.dest_lat, req.dest_lng,
    )
    return {
        "status": "success",
        "stop": {"name": req.stop_name, "lat": req.stop_lat, "lng": req.stop_lng},
        "destination": {"lat": req.dest_lat, "lng": req.dest_lng},
        "buses": [
            {
                "route_number": b.route_number,
                "boarding_stop": b.boarding_stop,
                "alighting_stop": b.alighting_stop,
                "alighting_lat": b.alighting_lat,
                "alighting_lng": b.alighting_lng,
                "transit_distance_km": b.transit_distance_km,
                "transit_duration_min": b.transit_duration_min,
                "dist_to_dest_km": b.dist_to_dest_km,
                "improvement_km": b.improvement_km,
                "fare": b.fare,
                "next_departure": b.next_departure,
                "departure_times": b.departure_times,
                "intermediate_stops": b.intermediate_stops,
                "total_stops_on_route": b.total_stops_on_route,
                "stop_sequence_index": b.stop_sequence_index,
                "polyline": b.polyline,
                "score": round(b.score, 1),
                "confidence": round(b.confidence, 1),
            }
            for b in buses
        ],
        "total_buses": len(buses),
    }

@router.post("/complete-journey")
async def build_complete_journey(req: BuildJourneyRequest):
    try:
        buses_at_stop = await journey_builder.find_buses_at_stop(
            req.stop_name, req.stop_lat, req.stop_lng,
            req.dest_lat, req.dest_lng,
        )
        matching_buses = [b for b in buses_at_stop if b.route_number == req.route_number]

        if not buses_at_stop:
            return {
                "status": "error",
                "message": "No buses available from this stop",
                "buses_found": 0,
            }

        if not matching_buses:
            return {
                "status": "error",
                "message": f"Bus {req.route_number} not found at {req.stop_name}",
                "buses_found": len(buses_at_stop),
                "available_routes": [b.route_number for b in buses_at_stop[:10]],
            }

        bus_option = matching_buses[0]

        stop = NearbyStop(
            name=req.stop_name,
            lat=req.stop_lat,
            lng=req.stop_lng,
            distance_km=0,
            walk_duration_min=0,
            walk_polyline=[],
            walk_instructions="",
        )

        walk_to_stop = await walking_router.get_walking_path(
            req.source_lat, req.source_lng, req.stop_lat, req.stop_lng
        )
        if walk_to_stop:
            stop.distance_km = walk_to_stop["distance_km"]
            stop.walk_duration_min = walk_to_stop["duration_minutes"]
            stop.walk_polyline = walk_to_stop["polyline"]
            stop.walk_instructions = walk_to_stop["instructions"]

        journey = await journey_builder.build_complete_journey(
            req.source_lat, req.source_lng, req.source_name,
            req.dest_lat, req.dest_lng, req.dest_name,
            stop, bus_option, req.group_size,
        )

        if not journey:
            return {
                "status": "error",
                "message": "Failed to build journey from this bus",
                "buses_found": len(buses_at_stop),
            }

        return {
            "status": "success",
            "journey": {
                "category": journey.category,
                "score": journey.score,
                "confidence": journey.confidence,
                "total_fare": journey.total_fare,
                "total_duration_minutes": journey.total_duration_minutes,
                "total_distance_km": journey.total_distance_km,
                "total_walking_km": journey.total_walking_km,
                "total_waiting_minutes": journey.total_waiting_minutes,
                "transfers": journey.transfers,
                "segments": journey.segments,
            },
            "stop": {
                "name": req.stop_name,
                "lat": req.stop_lat,
                "lng": req.stop_lng,
                "distance_km": stop.distance_km,
                "walk_duration_min": stop.walk_duration_min,
                "walk_polyline": stop.walk_polyline,
                "walk_instructions": stop.walk_instructions,
            },
        }
    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to build journey: {str(e)}",
            "buses_found": 0,
        }

@router.post("/plan-all")
async def plan_all_journeys(req: PlanAllRequest):
    result = await journey_builder.plan_all_journeys(
        req.source_lat, req.source_lng,
        req.dest_lat, req.dest_lng,
        req.source_name, req.dest_name,
        req.group_size, req.budget,
    )
    return result
