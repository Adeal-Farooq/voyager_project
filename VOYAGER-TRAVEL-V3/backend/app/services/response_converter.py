"""Converts JourneyResult from the new RAPTOR engine into the legacy RoutePlanResponse Pydantic models.

Maintains full backward compatibility with existing API contracts.
All new fields are added as optional to avoid breaking frontend code.
"""
from typing import List, Optional

from backend.app.journey.models import JourneyResult
from backend.app.recommendation.models import (
    UserPreference,
    RecommendationResult,
    Recommendation,
)
from backend.app.recommendation.recommendation_engine import RecommendationEngine
from backend.models.route import (
    RoutePlanResponse, Route, RouteSegment, RouteSummary, RouteScores,
)


# Singleton recommendation engine instance
_recommendation_engine: Optional[RecommendationEngine] = None


def get_recommendation_engine() -> RecommendationEngine:
    global _recommendation_engine
    if _recommendation_engine is None:
        _recommendation_engine = RecommendationEngine()
    return _recommendation_engine


def journey_result_to_route(
    journey_result: JourneyResult,
    recommendation: Optional[Recommendation] = None,
) -> Route:
    segments = []
    for seg in journey_result.segments:
        polyline = _convert_polyline(seg.polyline)
        intermediate = _convert_intermediate_stops(seg.intermediate_stops)

        route_seg = RouteSegment(
            type=_map_segment_type(seg.segment_type),
            from_name=seg.from_name,
            to_name=seg.to_name,
            from_lat=seg.from_lat,
            from_lng=seg.from_lng,
            to_lat=seg.to_lat,
            to_lng=seg.to_lng,
            distance_km=seg.distance_km,
            duration_minutes=seg.duration_minutes,
            fare=seg.fare,
            departure_time=seg.start_time,
            arrival_time=seg.end_time,
            polyline=polyline,
            route_number=seg.route_number,
            boarding_stop=seg.from_name if seg.segment_type in ("bus", "metro") else None,
            alighting_stop=seg.to_name if seg.segment_type in ("bus", "metro") else None,
            instructions=seg.instructions,
            intermediate_stops=intermediate,
        )
        segments.append(route_seg)

    if journey_result.summary:
        walk_km = (journey_result.summary.walking_time_minutes or 0) * 5.0 / 60.0
        summary = RouteSummary(
            total_fare=journey_result.summary.total_fare or 0.0,
            total_duration_minutes=journey_result.summary.total_duration_minutes or 0.0,
            total_distance_km=journey_result.summary.total_distance_km or 0.0,
            total_walking_km=round(walk_km, 3),
            total_waiting_minutes=journey_result.summary.waiting_time_minutes or 0.0,
            transfers=journey_result.summary.transfers or 0,
        )
    else:
        summary = RouteSummary(
            total_fare=0, total_duration_minutes=0, total_distance_km=0,
            total_walking_km=0, total_waiting_minutes=0, transfers=0,
        )

    scores = RouteScores(
        overall=journey_result.raw_scores.get("overall", 0.0) if journey_result.raw_scores else 0.0,
        time_efficiency=journey_result.raw_scores.get("time_efficiency", 0.0) if journey_result.raw_scores else 0.0,
        cost_efficiency=journey_result.raw_scores.get("cost_efficiency", 0.0) if journey_result.raw_scores else 0.0,
        walking_preference=journey_result.raw_scores.get("walking_preference", 0.0) if journey_result.raw_scores else 0.0,
        transfer_comfort=journey_result.raw_scores.get("transfer_comfort", 0.0) if journey_result.raw_scores else 0.0,
    )

    route = Route(
        strategy=journey_result.summary.strategy if journey_result.summary else "Balanced",
        segments=segments,
        summary=summary,
        scores=scores,
        validation_message=journey_result.segments[0].instructions if journey_result.segments else "",
    )

    if recommendation:
        route.scores.confidence_score = recommendation.confidence_score
        route.scores.reliability_score = recommendation.scores.get("reliability_score", 0.0)
        route.recommendation_reason = recommendation.recommendation_reason
        route.journey_type = recommendation.journey_type
        route.preference_weights = recommendation.preference_weights

    return route


def build_route_plan_response(
    journeys: List[JourneyResult],
    from_name: str = "",
    from_lat: float = 0.0,
    from_lng: float = 0.0,
    to_name: str = "",
    to_lat: float = 0.0,
    to_lng: float = 0.0,
    status: str = "success",
    generated_at: str = "",
    preference: Optional[str] = None,
) -> RoutePlanResponse:
    engine = get_recommendation_engine()
    user_pref = engine.preference_manager.parse_preference(preference)

    rec_result = engine.analyze(journeys, preference=user_pref)

    routes = []
    for i, j in enumerate(journeys):
        rec = rec_result.to_recommendation(i)
        routes.append(journey_result_to_route(j, recommendation=rec))

    return RoutePlanResponse(
        status=status,
        routes=routes,
        total_alternatives=len(routes),
        from_name=from_name,
        from_lat=from_lat,
        from_lng=from_lng,
        to_name=to_name,
        to_lat=to_lat,
        to_lng=to_lng,
        generated_at=generated_at or __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )


def _convert_polyline(polyline: List[dict]) -> List[List[float]]:
    if not polyline:
        return []
    result = []
    for p in polyline:
        if hasattr(p, "to_dict"):
            d = p.to_dict()
            result.append([d["lat"], d["lng"]])
        elif isinstance(p, dict):
            result.append([p.get("lat", 0), p.get("lng", 0)])
        elif isinstance(p, (list, tuple)):
            result.append([float(p[0]), float(p[1])])
    return result


def _convert_intermediate_stops(stops: List[dict]) -> List[str]:
    if not stops:
        return []
    names = []
    for s in stops:
        if isinstance(s, dict):
            names.append(s.get("name", ""))
        else:
            names.append(str(s))
    return [n for n in names if n]


def _map_segment_type(seg_type: str) -> str:
    mapping = {
        "walk": "walk",
        "transfer_walk": "walk",
        "dest_walk": "walk",
        "bus": "bus",
        "metro": "metro",
    }
    return mapping.get(seg_type, "walk")


def make_error_response(
    message: str,
    status: str = "error",
    from_name: str = "", from_lat: float = 0, from_lng: float = 0,
    to_name: str = "", to_lat: float = 0, to_lng: float = 0,
) -> RoutePlanResponse:
    return RoutePlanResponse(
        status=status,
        routes=[],
        total_alternatives=0,
        from_name=from_name,
        from_lat=from_lat,
        from_lng=from_lng,
        to_name=to_name,
        to_lat=to_lat,
        to_lng=to_lng,
        generated_at=__import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
