from .models import TripPlanRequest, ItineraryDay, StayRecommendation


def haversine(lat1, lng1, lat2, lng2):
    import math
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlng/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def recommend_stay(request: TripPlanRequest, days: list[ItineraryDay]) -> StayRecommendation | None:
    if request.num_days <= 1:
        return None

    if request.flexible_dates:
        return StayRecommendation(
            name="Hotel near City Center",
            lat=12.9716, lng=77.5946,
            cost_per_night=1800,
            total_cost=1800 * (request.num_days - 1),
            avg_daily_travel_distance_km=3.5,
            nights=request.num_days - 1,
            notes="Central location recommended for flexible itinerary.",
        )

    candidate_areas = {
        "mg_road": {"lat": 12.9716, "lng": 77.5946, "name": "MG Road / Central", "rate": 2500},
        "indiranagar": {"lat": 12.9718, "lng": 77.6404, "name": "Indiranagar", "rate": 2200},
        "koramangala": {"lat": 12.9355, "lng": 77.6249, "name": "Koramangala", "rate": 2000},
        "whitefield": {"lat": 12.9698, "lng": 77.7500, "name": "Whitefield", "rate": 1800},
        "jayanagar": {"lat": 12.9297, "lng": 77.5873, "name": "Jayanagar", "rate": 1800},
        "rajajinagar": {"lat": 12.9900, "lng": 77.5527, "name": "Rajajinagar", "rate": 1500},
        "basavanagudi": {"lat": 12.9411, "lng": 77.5676, "name": "Basavanagudi", "rate": 1500},
        "hebbal": {"lat": 13.0358, "lng": 77.5970, "name": "Hebbal", "rate": 2000},
    }

    if not days:
        best_area = candidate_areas["mg_road"]
        return StayRecommendation(
            name=best_area["name"], lat=best_area["lat"], lng=best_area["lng"],
            cost_per_night=best_area["rate"],
            total_cost=best_area["rate"] * (request.num_days - 1),
            nights=request.num_days - 1,
            avg_daily_travel_distance_km=0,
            notes="Nearest to your planned destinations.",
        )

    all_places = [p for day in days for p in day.places]
    if not all_places:
        return None

    avg_lat = sum(p.place.lat for p in all_places) / len(all_places)
    avg_lng = sum(p.place.lng for p in all_places) / len(all_places)

    best_area = min(candidate_areas.values(), key=lambda a: haversine(avg_lat, avg_lng, a["lat"], a["lng"]))
    avg_dist = haversine(avg_lat, avg_lng, best_area["lat"], best_area["lng"])

    total_night_cost = best_area["rate"] * (request.num_days - 1)
    rooms = max(1, (request.group_size + 1) // 2)

    return StayRecommendation(
        name=best_area["name"],
        lat=best_area["lat"],
        lng=best_area["lng"],
        cost_per_night=best_area["rate"],
        total_cost=total_night_cost * rooms,
        avg_daily_travel_distance_km=round(avg_dist, 1),
        nights=request.num_days - 1,
        notes=f"Centrally located near your planned places. Average daily travel: {avg_dist:.1f}km.",
    )
