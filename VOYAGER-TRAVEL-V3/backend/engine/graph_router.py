from typing import Optional, List, Dict, Tuple
from backend.engine.transit_graph import TransitGraph
from backend.engine.gtfs_validator import gtfs_validator
from backend.models.route import Route, RouteSegment, RouteSummary, RouteScores, RoutePlanResponse
from datetime import datetime


STRATEGIES = [
    ("Recommended", {"cost_time": 1.0, "cost_walk": 3.0, "cost_wait": 4.0, "cost_fare": 0.02, "cost_transfer": 600}),
    ("Fastest",     {"cost_time": 3.0, "cost_walk": 5.0, "cost_wait": 6.0, "cost_fare": 0.01, "cost_transfer": 800}),
    ("Cheapest",    {"cost_time": 0.5, "cost_walk": 2.0, "cost_wait": 3.0, "cost_fare": 0.10, "cost_transfer": 500}),
    ("Least Walking", {"cost_time": 0.8, "cost_walk": 8.0, "cost_wait": 3.0, "cost_fare": 0.02, "cost_transfer": 600}),
    ("Least Transfers", {"cost_time": 0.8, "cost_walk": 3.0, "cost_wait": 3.0, "cost_fare": 0.02, "cost_transfer": 2000}),
]


class GraphRouter:
    def plan(self, source_lat: float, source_lng: float, dest_lat: float, dest_lng: float,
             group_size: int = 1, budget: float = None,
             source_name: str = None, dest_name: str = None) -> RoutePlanResponse:

        if source_name is None:
            src_bus = self._import_db().find_nearby_bus_stops(source_lat, source_lng, 0.8) or []
            src_metro = self._import_db().find_nearby_metro_stations(source_lat, source_lng, 1.5) or []
            source_name = src_bus[0]["name"] if src_bus else src_metro[0]["name"] if src_metro else f"{source_lat:.4f},{source_lng:.4f}"
        if dest_name is None:
            dst_bus = self._import_db().find_nearby_bus_stops(dest_lat, dest_lng, 0.8) or []
            dst_metro = self._import_db().find_nearby_metro_stations(dest_lat, dest_lng, 1.5) or []
            dest_name = dst_bus[0]["name"] if dst_bus else dst_metro[0]["name"] if dst_metro else f"{dest_lat:.4f},{dest_lng:.4f}"

        all_routes = []
        seen_signatures = set()

        for strategy_name, weights in STRATEGIES:
            route = self._route_with_weights(
                source_lat, source_lng, source_name,
                dest_lat, dest_lng, dest_name,
                group_size, budget, weights
            )
            if route is None:
                continue

            sig = tuple((s["type"], s["from_name"], s["to_name"]) for s in route["segments"])
            if sig in seen_signatures:
                continue
            seen_signatures.add(sig)

            scores = self._compute_scores(route)
            route_obj = self._to_route_model(route, strategy_name, scores)

            if route_obj.summary.total_walking_km > 0.8 * len([s for s in route["segments"] if s["type"] == "walk"]):
                pass

            all_routes.append(route_obj)

        all_routes.sort(key=lambda r: r.scores.overall, reverse=True)

        return RoutePlanResponse(
            status="success",
            routes=all_routes[:5],
            total_alternatives=len(all_routes),
            from_name=source_name,
            from_lat=source_lat,
            from_lng=source_lng,
            to_name=dest_name,
            to_lat=dest_lat,
            to_lng=dest_lng,
            generated_at=datetime.now().isoformat(),
        )

    def _route_with_weights(self, source_lat, source_lng, source_name,
                             dest_lat, dest_lng, dest_name,
                             group_size, budget, weights) -> Optional[dict]:

        import backend.engine.transit_graph as tg
        orig_time = tg.COST_TIME
        orig_walk = tg.COST_WALK
        orig_wait = tg.COST_WAIT
        orig_fare = tg.COST_FARE
        orig_transfer = tg.COST_TRANSFER

        try:
            tg.COST_TIME = weights["cost_time"]
            tg.COST_WALK = weights["cost_walk"]
            tg.COST_WAIT = weights["cost_wait"]
            tg.COST_FARE = weights["cost_fare"]
            tg.COST_TRANSFER = weights["cost_transfer"]

            g = TransitGraph()
            g.build(source_lat, source_lng, source_name,
                    dest_lat, dest_lng, dest_name,
                    group_size, budget)

            result = g.dijkstra("cost")
            if result is None:
                return None

            path, total_cost, edge_used = result
            if len(path) < 2:
                return None

            route = g.path_to_route(path, edge_used, group_size)
            if route is None:
                return None

            valid_q, q_msg = g.validate_route_quality(route)
            if not valid_q:
                return None

            return route

        finally:
            tg.COST_TIME = orig_time
            tg.COST_WALK = orig_walk
            tg.COST_WAIT = orig_wait
            tg.COST_FARE = orig_fare
            tg.COST_TRANSFER = orig_transfer

    def _compute_scores(self, route: dict) -> dict:
        s = route["summary"]
        segments = route["segments"]

        fare_score = max(0, 100 - min(s["total_fare"] / 2, 100))
        dur_score = max(0, 100 - min(s["total_duration_minutes"] * 1.5, 100))
        walk_ratio = s["total_walking_km"] / max(s["total_distance_km"], 0.1)
        walk_score = max(0, 100 - min(walk_ratio * 150, 100))
        transfer_score = max(0, 100 - s["transfers"] * 25)

        walk_legs = sum(1 for seg in segments if seg["type"] == "walk")
        walk_ratio = walk_legs / max(len(segments), 1)
        walk_leg_penalty = walk_ratio * 20

        overall = max(0, min(100,
            fare_score * 0.15 +
            dur_score * 0.35 +
            walk_score * 0.25 +
            transfer_score * 0.25 -
            walk_leg_penalty
        ))

        return {
            "overall": round(overall, 1),
            "time_efficiency": round(dur_score, 1),
            "cost_efficiency": round(fare_score, 1),
            "walking_preference": round(walk_score, 1),
            "transfer_comfort": round(transfer_score, 1),
        }

    def _to_route_model(self, route: dict, strategy: str, scores: dict) -> Route:
        segments = []
        for s in route["segments"]:
            segments.append(RouteSegment(
                type=s["type"],
                from_name=s["from_name"],
                to_name=s["to_name"],
                from_lat=s["from_lat"],
                from_lng=s["from_lng"],
                to_lat=s["to_lat"],
                to_lng=s["to_lng"],
                distance_km=s["distance_km"],
                duration_minutes=s["duration_minutes"],
                fare=s["fare"],
                departure_time=s["departure_time"],
                arrival_time=s["arrival_time"],
                polyline=s["polyline"],
                route_number=s.get("route_number"),
                boarding_stop=s.get("boarding_stop"),
                alighting_stop=s.get("alighting_stop"),
                instructions=s["instructions"],
                intermediate_stops=s.get("intermediate_stops", []),
            ))

        summary_data = route["summary"]
        summary = RouteSummary(
            total_fare=summary_data["total_fare"],
            total_duration_minutes=summary_data["total_duration_minutes"],
            total_distance_km=summary_data["total_distance_km"],
            total_walking_km=summary_data["total_walking_km"],
            total_waiting_minutes=summary_data.get("total_waiting_minutes", 0),
            transfers=summary_data["transfers"],
            gtfs_validated=summary_data.get("gtfs_validated", False),
        )

        return Route(
            strategy=strategy,
            segments=segments,
            summary=summary,
            scores=RouteScores(**scores),
            validation_message="",
        )

    def _import_db(self):
        from backend.core.database import db
        return db


graph_router = GraphRouter()
