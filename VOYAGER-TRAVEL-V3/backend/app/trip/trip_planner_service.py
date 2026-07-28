from .models import (
    TripPlanRequest, TripPlanResponse, Place, BudgetBreakdown, TripSummary,
    DestinationSuggestions, PlaceSuggestion, EditAction, ItineraryDay,
)
from .places_discovery import discover_places, suggest_destinations
from .itinerary_builder import build_itinerary
from .budget_engine import compute_budget, suggest_budget_fixes, suggest_surplus_upgrades
from .stay_recommender import recommend_stay
from .places_data import BENGALURU_PLACES

import math


class TripPlannerService:

    def __init__(self):
        self._place_cache = None

    def get_destination_suggestions(self, climate: str = "", max_distance: int = 200, theme: str = "") -> DestinationSuggestions:
        raw = suggest_destinations(climate, max_distance, theme)
        items = [PlaceSuggestion(name=r["name"], lat=r["lat"], lng=r["lng"], reason=r["reason"]) for r in raw]
        return DestinationSuggestions(suggestions=items)

    def plan_trip(self, request: TripPlanRequest) -> TripPlanResponse:
        if not request.interests:
            request.interests = ["nature", "food", "relaxation"]

        places = discover_places(request)

        if len(places) < request.num_days:
            places = self._widen_interest_filter(request, places)

        days = build_itinerary(places, request)

        budget = compute_budget(request, days)

        stay_rec = recommend_stay(request, days)

        total_places = sum(len(d.places) for d in days)
        total_visit = sum(d.total_visit_minutes for d in days)
        total_transport = sum(d.total_transport_minutes for d in days)
        total_cost = sum(d.total_cost for d in days) + (stay_rec.total_cost if stay_rec else 0)
        util_pct = round(min(100, (budget.total_spent / max(budget.total_budget, 1)) * 100), 1)

        top_rec = f"Best plan for your ₹{budget.total_budget:.0f} budget and interests — {total_places} places over {request.num_days} days."
        if total_visit > 0:
            ratio = total_transport / max(total_visit, 1)
            if ratio < 0.15:
                top_rec += " Minimal travel time between spots."
            elif ratio > 0.4:
                top_rec += " Efficiency can be improved by grouping nearby options together."

        budget_fixes = suggest_budget_fixes(days, budget)
        surplus_upgrades = suggest_surplus_upgrades(budget)

        message_parts = []
        if budget.total_spent > budget.total_budget:
            message_parts.append(f"⚠️ Projected spend (₹{budget.total_spent:.0f}) exceeds your budget (₹{budget.total_budget:.0f}). {budget_fixes[0]['suggestion'] if budget_fixes else 'Consider adjusting your budget or trimming some places.'}")
        if stay_rec and stay_rec.total_cost > budget.total_budget * 0.4:
            message_parts.append(f"🏨 Stay cost (₹{stay_rec.total_cost:.0f}) is high relative to total budget. Consider a budget-friendly area.")
        if surplus_upgrades:
            message_parts.append(f"💰 Budget surplus available. {surplus_upgrades[0]['suggestion']}")
        if len(places) < request.num_days * 2:
            message_parts.append("ℹ️ Fewer places available for your interests than expected. Expanded filter to include related categories.")

        message = " | ".join(message_parts) if message_parts else ""

        if stay_rec:
            top_rec += f" Recommended stay: {stay_rec.name}."

        summary = TripSummary(
            total_places=total_places,
            total_sightseeing_minutes=total_visit,
            total_transport_minutes=total_transport,
            total_cost=round(total_cost, 2),
            budget_utilization_pct=util_pct,
            top_recommendation=top_rec,
            stay=stay_rec,
        )

        return TripPlanResponse(
            status="success",
            days=days,
            budget=budget,
            summary=summary,
            message=message,
        )

    def edit_trip(self, original: TripPlanResponse, action: EditAction, request: TripPlanRequest) -> TripPlanResponse:
        days = original.days
        if action.action == "swap" and action.day_number <= len(days):
            day = days[action.day_number - 1]
            if action.place_index is not None and 0 <= action.place_index < len(day.places):
                old_place = day.places[action.place_index]
                new_place = self._find_place_by_name(action.new_place_name or "")
                if new_place:
                    day.places[action.place_index].place = new_place
                    day.places[action.place_index].entry_cost_total = new_place.entry_fee_per_person * request.group_size
                    day.places[action.place_index].food_cost_estimate = new_place.avg_food_cost_nearby * request.group_size
                    day.places[action.place_index].visit_duration_minutes = new_place.visit_duration_minutes
                    day.total_visit_minutes = sum(p.visit_duration_minutes for p in day.places)
                    day.total_cost = sum(p.entry_cost_total for p in day.places)

        elif action.action == "remove" and action.day_number <= len(days):
            day = days[action.day_number - 1]
            if action.place_index is not None and 0 <= action.place_index < len(day.places):
                day.places.pop(action.place_index)
                for idx, p in enumerate(day.places):
                    p.order = idx
                day.total_visit_minutes = sum(p.visit_duration_minutes for p in day.places)
                day.total_cost = sum(p.entry_cost_total for p in day.places)
                day.transport_segments = []
                for i in range(len(day.places) - 1):
                    day.transport_segments.append(self._make_transport_segment(day.places[i].place, day.places[i + 1].place))

        elif action.action == "reorder" and action.new_order and action.day_number <= len(days):
            day = days[action.day_number - 1]
            if len(action.new_order) == len(day.places):
                reordered = [day.places[i] for i in action.new_order if 0 <= i < len(day.places)]
                if len(reordered) == len(day.places):
                    day.places = reordered
                    for idx, p in enumerate(day.places):
                        p.order = idx
                    day.transport_segments = []
                    for i in range(len(day.places) - 1):
                        day.transport_segments.append(self._make_transport_segment(day.places[i].place, day.places[i + 1].place))

        budget = compute_budget(request, days)
        total_places = sum(len(d.places) for d in days)
        total_visit = sum(d.total_visit_minutes for d in days)
        total_transport = sum(d.total_transport_minutes for d in days)
        total_cost = sum(d.total_cost for d in days)

        return TripPlanResponse(
            status="success",
            days=days,
            budget=budget,
            summary=TripSummary(
                total_places=total_places,
                total_sightseeing_minutes=total_visit,
                total_transport_minutes=total_transport,
                total_cost=round(total_cost, 2),
                budget_utilization_pct=round(min(100, (budget.total_spent / max(budget.total_budget, 1)) * 100), 1),
                top_recommendation=f"Updated trip — {total_places} places over {request.num_days} days.",
            ),
        )

    def _make_transport_segment(self, from_place: Place, to_place: Place):
        from .itinerary_builder import haversine
        dist = haversine(from_place.lat, from_place.lng, to_place.lat, to_place.lng)
        from .itinerary_builder import _estimate_fare
        return type("TransportSegment", (), {
            "from_name": from_place.name, "to_name": to_place.name,
            "mode": "bus" if dist > 2 else "walk",
            "duration_minutes": max(10, int(dist * 12)),
            "fare": _estimate_fare(dist),
            "distance_km": round(dist, 2),
            "route_details": None, "polyline": [],
        })()

    def _find_place_by_name(self, name: str) -> Place | None:
        from .places_data import BENGALURU_PLACES
        for p in BENGALURU_PLACES:
            if name.lower() in p["name"].lower():
                from .models import Place
                return Place(**p)
        return None

    def _widen_interest_filter(self, request: TripPlanRequest, current_places: list[Place]) -> list[Place]:
        if len(current_places) >= request.num_days * 2:
            return current_places

        all_places = []
        from .places_data import BENGALURU_PLACES
        from .models import Place
        for p in BENGALURU_PLACES:
            all_places.append(Place(**p))

        seen_ids = {p.id for p in current_places}
        extras = [p for p in all_places if p.id not in seen_ids]

        extras.sort(key=lambda p: p.rating, reverse=True)
        needed = max(request.num_days * 2 - len(current_places), 1)
        current_places.extend(extras[:needed])
        return current_places


trip_planner_service = TripPlannerService()
