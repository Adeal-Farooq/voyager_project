import math
from .models import TripPlanRequest, Place, PlaceVisit, ItineraryDay, TransportSegment


def haversine(lat1, lng1, lat2, lng2):
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlng/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def greedy_cluster(places: list[Place], num_days: int) -> list[list[Place]]:
    if not places:
        return [[] for _ in range(num_days)]
    if num_days <= 1:
        return [places]

    centroids = []
    cluster_assignments = [-1] * len(places)

    step = max(1, len(places) // num_days)
    for i in range(min(num_days, len(places))):
        idx = min(i * step, len(places) - 1)
        centroids.append((places[idx].lat, places[idx].lng))
        cluster_assignments[idx] = i

    for _ in range(20):
        changed = False
        for i, p in enumerate(places):
            best_dist = float("inf")
            best_c = cluster_assignments[i]
            for c_idx, (clat, clng) in enumerate(centroids):
                d = haversine(p.lat, p.lng, clat, clng)
                if d < best_dist:
                    best_dist = d
                    best_c = c_idx
            if cluster_assignments[i] != best_c:
                cluster_assignments[i] = best_c
                changed = True
        if not changed:
            break
        centroids = []
        for c_idx in range(len(centroids)):
            members = [places[i] for i in range(len(places)) if cluster_assignments[i] == c_idx]
            if members:
                avg_lat = sum(m.lat for m in members) / len(members)
                avg_lng = sum(m.lng for m in members) / len(members)
                centroids[c_idx] = (avg_lat, avg_lng)

    clusters = [[] for _ in range(num_days)]
    for i, c_idx in enumerate(cluster_assignments):
        if 0 <= c_idx < num_days:
            clusters[c_idx].append(places[i])

    empty_clusters = [i for i, c in enumerate(clusters) if not c]
    if empty_clusters:
        all_assigned = [p for i, p in enumerate(places) if cluster_assignments[i] < num_days]
        all_assigned = list(dict.fromkeys(all_assigned))
        if all_assigned:
            all_assigned.sort(key=lambda p: p.rating, reverse=True)
            clusters = [[] for _ in range(num_days)]
            for i, p in enumerate(all_assigned):
                clusters[i % num_days].append(p)

    return clusters


def order_within_cluster(places: list[Place], request: TripPlanRequest) -> list[Place]:
    if len(places) <= 1:
        return places

    ordered = list(places)
    time_window_constraints = _get_time_window_constraints()

    for key_place_idx, key_place in enumerate(ordered):
        best_times = key_place.best_times
        constraint = time_window_constraints.get(key_place.category, []) + [t for t in best_times if t in time_window_constraints]
        for forced_slot in constraint:
            slot_map = {"early_morning": 1, "morning": 2, "afternoon": 3, "evening": 4, "night": 5}
            target = slot_map.get(forced_slot, 2)
            current = (key_place_idx / max(len(ordered) - 1, 1)) * 4 + 1
            if abs(current - target) > 1:
                insertion_point = max(0, min(len(ordered) - 1, int((target - 1) * (len(ordered) - 1) / 4)))
                ordered.remove(key_place)
                ordered.insert(insertion_point, key_place)
                break

    for i in range(len(ordered) - 1):
        best_swap = None
        best_dist = haversine(ordered[i].lat, ordered[i].lng, ordered[i + 1].lat, ordered[i + 1].lng)
        for j in range(i + 2, len(ordered)):
            new_dist = haversine(ordered[i].lat, ordered[i].lng, ordered[j].lat, ordered[j].lng)
            if new_dist < best_dist * 0.7:
                best_swap = j
                best_dist = new_dist
        if best_swap is not None:
            ordered[i + 1], ordered[best_swap] = ordered[best_swap], ordered[i + 1]

    optimized = [ordered[0]]
    remaining = ordered[1:]
    while remaining:
        last = optimized[-1]
        nearest_idx = min(range(len(remaining)), key=lambda i: haversine(last.lat, last.lng, remaining[i].lat, remaining[i].lng))
        optimized.append(remaining.pop(nearest_idx))

    return optimized


def _get_time_window_constraints():
    return {
        "early_morning": ["sunrise", "scenic", "viewpoint"],
        "morning": [],
        "afternoon": ["museum", "indoor", "mall"],
        "evening": ["sunset", "rooftop"],
        "night": ["nightlife", "pub", "bar", "club"],
    }


def _time_score_constraint(place: Place, position: int, total: int) -> float:
    if not place.best_times:
        return 1.0
    slot_map = {"early_morning": 0, "morning": 1, "afternoon": 2, "evening": 3, "night": 4}
    normalized_pos = position / max(total - 1, 1) * 4
    best_scores = [1 - min(abs(normalized_pos - slot_map.get(t, 2)), 4) / 4 for t in place.best_times]
    return max(best_scores)


def build_itinerary(places: list[Place], request: TripPlanRequest) -> list[ItineraryDay]:
    num_days = request.num_days
    pace = request.pace
    multiplier = {"relaxed": 2, "balanced": 3, "packed": 5}.get(pace, 3)
    target_places = max(1, num_days * multiplier)
    if len(places) > target_places:
        places = places[:target_places]

    clusters = greedy_cluster(places, num_days)

    days = []
    for day_idx in range(num_days):
        cluster = clusters[day_idx] if day_idx < len(clusters) else []
        ordered = order_within_cluster(cluster, request)

        total_visit_minutes = sum(p.visit_duration_minutes for p in ordered)
        total_transport_minutes = 0
        total_buffer_minutes = 0
        total_cost = 0
        transport_segments = []

        for i, p in enumerate(ordered):
            total_cost += p.entry_fee_per_person * request.group_size
            if i < len(ordered) - 1:
                dist = haversine(p.lat, p.lng, ordered[i + 1].lat, ordered[i + 1].lng)
                transport_time = max(10, int(dist * 12))
                total_transport_minutes += transport_time
                fare_est = _estimate_fare(dist)
                transport_segments.append(TransportSegment(
                    from_name=p.name, to_name=ordered[i + 1].name,
                    mode="bus" if dist > 2 else "walk", duration_minutes=transport_time,
                    fare=fare_est, distance_km=round(dist, 2),
                ))

        total_buffer_minutes = max(0, (720 - total_visit_minutes - total_transport_minutes))
        if pace == "relaxed":
            total_buffer_minutes = max(total_buffer_minutes, 120)

        clat = sum(p.lat for p in ordered) / len(ordered) if ordered else 12.9716
        clng = sum(p.lng for p in ordered) / len(ordered) if ordered else 77.5946

        places_visits = []
        for idx, p in enumerate(ordered):
            places_visits.append(PlaceVisit(
                place=p, order=idx, visit_duration_minutes=p.visit_duration_minutes,
                entry_cost_total=p.entry_fee_per_person * request.group_size,
                food_cost_estimate=p.avg_food_cost_nearby * request.group_size,
            ))

        days.append(ItineraryDay(
            day_number=day_idx + 1,
            places=places_visits,
            transport_segments=transport_segments,
            total_visit_minutes=total_visit_minutes,
            total_transport_minutes=total_transport_minutes,
            total_buffer_minutes=total_buffer_minutes,
            total_cost=total_cost,
            cluster_center_lat=clat,
            cluster_center_lng=clng,
        ))

    return days


def _estimate_fare(distance_km: float) -> float:
    if distance_km <= 2:
        return 10
    elif distance_km <= 5:
        return 20
    elif distance_km <= 10:
        return 35
    elif distance_km <= 20:
        return 50
    else:
        return 80
