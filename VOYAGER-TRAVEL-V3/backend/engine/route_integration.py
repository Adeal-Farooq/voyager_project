from backend.engine.graph_router import graph_router
from backend.models.route import RoutePlanResponse


def plan_route(source_lat: float, source_lng: float,
               dest_lat: float, dest_lng: float,
               group_size: int = 1, budget: float = None,
               source_name: str = None, dest_name: str = None) -> RoutePlanResponse:
    return graph_router.plan(
        source_lat=source_lat, source_lng=source_lng,
        dest_lat=dest_lat, dest_lng=dest_lng,
        group_size=group_size, budget=budget,
        source_name=source_name, dest_name=dest_name,
    )
