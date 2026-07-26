from typing import Optional
from backend.services.gtfs_service import gtfs_loader, _now, _time_to_seconds


class TripValidationResult:
    def __init__(self):
        self.is_valid = True
        self.message = ""


class GtfsTripValidator:
    def __init__(self):
        gtfs_loader.load()

    def resolve_stop(self, name: str) -> Optional[str]:
        return gtfs_loader._resolve_name(name)

    def get_shape_path(self, route_number: str) -> Optional[list]:
        return gtfs_loader.get_shape_path_for_route(route_number)

    def get_shape_between(self, from_name: str, to_name: str) -> Optional[list]:
        return gtfs_loader.get_shape_between_stops(from_name, to_name)

    def get_routes_at_stop(self, stop_name: str) -> list:
        return gtfs_loader.get_all_routes_at_stop(stop_name)

    def get_buses_at_stop(self, stop_name: str) -> dict:
        return gtfs_loader.get_all_buses_at_stop(stop_name)

    def get_stops_on_route(self, route_number: str, from_lat: float, from_lng: float,
                           dest_lat: float, dest_lng: float, max_stops: int = 15) -> list:
        return gtfs_loader.find_stops_on_route_toward_dest(
            route_number, from_lat, from_lng, dest_lat, dest_lng, max_stops
        )

    def get_next_departure(self, route_number: str, stop_name: str) -> Optional[str]:
        buses = self.get_buses_at_stop(stop_name)
        times = buses.get(route_number, [])
        if not times:
            return None
        now = _now()
        current_seconds = now.hour * 3600 + now.minute * 60 + now.second
        future = [t for t in times if _time_to_seconds(t) >= current_seconds]
        return future[0] if future else times[0]

    def validate_bus_trip(self, route_number: str, boarding_stop: str,
                          alighting_stop: str) -> TripValidationResult:
        result = TripValidationResult()

        shape = self.get_shape_path(route_number)
        if not shape or len(shape) < 2:
            result.is_valid = False
            result.message = f"No shape for route {route_number}"
            return result

        resolved_boarding = self.resolve_stop(boarding_stop)
        if not resolved_boarding:
            result.is_valid = False
            result.message = f"Boarding stop '{boarding_stop}' not found in GTFS"
            return result

        buses = self.get_buses_at_stop(resolved_boarding)
        if not buses or route_number not in buses:
            alt_routes = [k for k in buses.keys() if route_number in k or k in route_number]
            if not alt_routes:
                result.is_valid = False
                result.message = f"Route {route_number} not found at {boarding_stop}"
                return result

        departure = self.get_next_departure(route_number, resolved_boarding)
        if not departure:
            result.is_valid = False
            result.message = f"No future departures for {route_number} at {boarding_stop}"
            return result

        result.message = f"Valid: {route_number} at {departure}"
        return result

    def find_routes_between(self, from_stop: str, to_stop: str) -> list:
        resolved_from = self.resolve_stop(from_stop)
        resolved_to = self.resolve_stop(to_stop)
        if not resolved_from or not resolved_to:
            return []
        from_buses = self.get_buses_at_stop(resolved_from)
        to_buses = self.get_buses_at_stop(resolved_to)
        common = set(from_buses.keys()) & set(to_buses.keys())
        return sorted(common)


gtfs_validator = GtfsTripValidator()
