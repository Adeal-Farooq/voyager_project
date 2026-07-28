from .models import TripPlanRequest, ItineraryDay, BudgetBreakdown, BudgetCategory

DEFAULT_BUDGET_SPLIT = {
    "stay": 0.35,
    "food": 0.25,
    "transport": 0.15,
    "attractions": 0.20,
    "misc": 0.05,
}


def compute_budget(request: TripPlanRequest, days: list[ItineraryDay]) -> BudgetBreakdown:
    total_budget = request.budget
    if request.budget_is_per_person:
        total_budget = request.budget * request.group_size

    if request.budget_split:
        split = request.budget_split
    else:
        split = DEFAULT_BUDGET_SPLIT

    stay_cost = _estimate_stay_cost(request)
    food_cost = sum(p.food_cost_estimate for day in days for p in day.places)
    transport_cost = sum(seg.fare for day in days for seg in day.transport_segments)
    attractions_cost = sum(p.entry_cost_total for day in days for p in day.places)
    misc_cost = sum(day.total_cost * 0.05 for day in days)

    if days:
        misc_cost = max(misc_cost, sum(day.total_cost for day in days) * 0.03)

    total_spent = stay_cost + food_cost + transport_cost + attractions_cost + misc_cost

    def make_cat(alloc_pct: float, spent: float) -> BudgetCategory:
        allocated = total_budget * alloc_pct if request.budget_split is None else total_budget * alloc_pct
        return BudgetCategory(allocated=round(allocated, 2), spent=round(spent, 2), remaining=round(max(0, allocated - spent), 2))

    return BudgetBreakdown(
        total_budget=round(total_budget, 2),
        total_spent=round(total_spent, 2),
        total_remaining=round(max(0, total_budget - total_spent), 2),
        stay=make_cat(split.get("stay", 0.35), stay_cost),
        food=make_cat(split.get("food", 0.25), food_cost),
        transport=make_cat(split.get("transport", 0.15), transport_cost),
        attractions=make_cat(split.get("attractions", 0.20), attractions_cost),
        misc=make_cat(split.get("misc", 0.05), misc_cost),
    )


def _estimate_stay_cost(request: TripPlanRequest) -> float:
    if request.num_days <= 1:
        return 0
    rate_per_night = _estimate_hotel_rate(request.destination)
    nights = request.num_days - 1
    rooms = max(1, (request.group_size + 1) // 2)
    return rate_per_night * nights * rooms


def _estimate_hotel_rate(destination: str) -> float:
    budget_cities = {"mysuru", "hampi", "gokarna", "chikmagalur"}
    premium_cities = {"coorg", "kabini", "nandi"}
    dest_lower = destination.lower()
    if dest_lower in premium_cities:
        return 3000
    elif dest_lower in budget_cities:
        return 1200
    else:
        return 1800


def suggest_budget_fixes(days: list[ItineraryDay], budget: BudgetBreakdown) -> list[dict]:
    fixes = []
    if budget.total_spent > budget.total_budget:
        overshoot = budget.total_spent - budget.total_budget
        for day in days:
            for pv in day.places:
                if pv.entry_cost_total > 0 and overshoot > 0:
                    fixes.append({
                        "type": "swap_free_alternative",
                        "place_name": pv.place.name,
                        "savings": pv.entry_cost_total,
                        "suggestion": f"Replace {pv.place.name} with a free attraction nearby.",
                    })
                    overshoot -= pv.entry_cost_total
                    if overshoot <= 0:
                        break
            if overshoot <= 0:
                break

        if overshoot > 0 and days:
            lowest_place = None
            lowest_score = float("inf")
            for day in days:
                for pv in day.places:
                    total_cost = pv.entry_cost_total + pv.food_cost_estimate
                    if total_cost < lowest_score and total_cost > 0:
                        lowest_score = total_cost
                        lowest_place = pv
            if lowest_place:
                fixes.append({
                    "type": "remove_place",
                    "place_name": lowest_place.place.name,
                    "savings": lowest_score,
                    "suggestion": f"Remove {lowest_place.place.name} (saves ₹{lowest_score:.0f}).",
                })

    if budget.total_remaining > budget.total_budget * 0.2:
        fixes.append({
            "type": "surplus",
            "savings": 0,
            "suggestion": "You have budget surplus. Consider upgrading to premium dining or adding a guided experience.",
        })

    return fixes


def suggest_surplus_upgrades(budget: BudgetBreakdown) -> list[dict]:
    upgrades = []
    if budget.total_remaining > 500:
        upgrades.append({
            "type": "dining_upgrade",
            "cost": min(budget.total_remaining * 0.3, 1000),
            "suggestion": "Upgrade one meal to a premium restaurant experience.",
        })
    if budget.total_remaining > 1000:
        upgrades.append({
            "type": "guided_tour",
            "cost": min(budget.total_remaining * 0.5, 2000),
            "suggestion": "Add a guided tour at a major attraction for an enriched experience.",
        })
    if budget.total_remaining > 2000:
        upgrades.append({
            "type": "extra_place",
            "cost": min(budget.total_remaining * 0.4, 1500),
            "suggestion": "Add an extra offbeat attraction that didn't make the initial plan.",
        })
    return upgrades
