import math
from .places_data import BENGALURU_PLACES
from .models import Place, TripPlanRequest

GROUP_TYPE_FILTERS = {
    "solo": {},
    "couple": {},
    "friends": {},
    "family_with_kids": {"family_friendly": True},
    "family_without_kids": {},
    "seniors": {"physically_demanding": False},
}

INTEREST_TAG_MAP = {
    "nature": "nature",
    "history": "history",
    "heritage": "heritage",
    "food": "food",
    "adventure": "adventure",
    "shopping": "shopping",
    "nightlife": "nightlife",
    "relaxation": "relaxation",
    "wellness": "relaxation",
    "offbeat": "offbeat",
    "religious": "religious",
    "spiritual": "spiritual",
    "museums": "museums",
    "art": "museums",
    "photography": "photography",
    "education": "education",
    "family": "family",
}

def haversine(lat1, lng1, lat2, lng2):
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlng/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def get_all_places() -> list[Place]:
    return [Place(**p) for p in BENGALURU_PLACES]

def get_places_by_category(category: str) -> list[Place]:
    return [Place(**p) for p in BENGALURU_PLACES if p["category"] == category]

def suggest_destinations(preferred_climate: str = "", max_distance_km: int = 200, trip_theme: str = "") -> list[dict]:
    return [
        {"name": "Mysuru", "lat": 12.2958, "lng": 76.6394, "reason": "Heritage city with palaces, temples, and gardens — perfect for a culture trip within 3 hours."},
        {"name": "Coorg", "lat": 12.4244, "lng": 75.7386, "reason": "Misty coffee plantations and lush green hills — ideal for nature lovers and relaxation."},
        {"name": "Chikmagalur", "lat": 13.3161, "lng": 75.7740, "reason": "Scenic hill station with trekking trails and coffee estates — great for adventure seekers."},
        {"name": "Hampi", "lat": 15.3350, "lng": 76.4600, "reason": "UNESCO World Heritage site with stunning Vijayanagara Empire ruins."},
        {"name": "Gokarna", "lat": 14.5473, "lng": 74.3191, "reason": "Serene beach town with temples and coastal treks — offbeat and spiritual."},
    ]

def compute_relevance_score(place: dict, request: TripPlanRequest) -> float:
    interest_tags = [INTEREST_TAG_MAP.get(i.lower(), i.lower()) for i in request.interests]
    user_tags_lower = set(t.lower() for t in request.interests)

    place_tags_lower = set(t.lower() for t in place.get("tags", []))
    matched = place_tags_lower & user_tags_lower
    interest_match = len(matched) / max(len(user_tags_lower), 1)
    interest_match = min(interest_match, 1.0)

    rating_normalized = place.get("rating", 0) / 5.0

    group_type = request.group_type
    if group_type == "family_with_kids" and not place.get("family_friendly", True):
        group_fit = 0.0
    elif group_type == "family_with_kids" and place["category"] in ("nightlife",):
        group_fit = 0.0
    elif group_type == "seniors" and place.get("physically_demanding", False):
        group_fit = 0.3
    elif group_type == "seniors" and place.get("category") in ("adventure",):
        group_fit = 0.3
    else:
        group_fit = 1.0

    crowd_penalty = 0.5
    if place.get("crowd_info"):
        scores = {"low": 1.0, "medium": 0.7, "high": 0.3}
        vals = [scores.get(v, 0.5) for v in place["crowd_info"].values()]
        crowd_penalty = sum(vals) / len(vals) if vals else 0.5

    uniqueness = 0.0
    if "offbeat" in place_tags_lower and "offbeat" in user_tags_lower:
        uniqueness = 0.5
    elif "offbeat" in place_tags_lower:
        uniqueness = 0.2

    score = (interest_match * 0.35) + (rating_normalized * 0.25) + (group_fit * 0.20) + (crowd_penalty * 0.10) + (uniqueness * 0.10)
    return round(score * 100, 1)


def discover_places(request: TripPlanRequest) -> list[Place]:
    all_places = get_all_places()
    scored_places = []

    for p in all_places:
        pd = p.model_dump() if hasattr(p, 'model_dump') else p
        score = compute_relevance_score(pd if isinstance(pd, dict) else p.__dict__, request)
        why_parts = []
        if request.interests:
            matched_interests = [i for i in request.interests if INTEREST_TAG_MAP.get(i.lower(), i.lower()) in (t.lower() for t in p.tags)]
            if matched_interests:
                why_parts.append(f"Matches your interest in {', '.join(matched_interests[:2])}")
        rating = p.rating
        if rating >= 4.0:
            why_parts.append("highly rated")
        elif rating >= 3.5:
            why_parts.append("well reviewed")
        if request.group_type == "family_with_kids" and p.family_friendly:
            why_parts.append("good fit for families")
        if request.group_type == "seniors" and not p.physically_demanding:
            why_parts.append("suitable for seniors")
        p.why_recommended = " — ".join(why_parts[:3]) if why_parts else ""
        scored_places.append((score, p))

    scored_places.sort(key=lambda x: -x[0])

    interest_count = len(request.interests) if request.interests else 1
    max_places = request.num_days * _pace_multiplier(request.pace)
    pool_size = min(len(scored_places), max(max_places * 2, interest_count * 3))

    selected = []
    category_counts = {}
    for score, place in scored_places:
        if len(selected) >= pool_size:
            break
        cat = place.category
        cat_count = category_counts.get(cat, 0)
        total_selected = len(selected)
        cap = max(1, int(pool_size * 0.4))
        if len(request.interests) <= 1:
            cap = pool_size
        if cat_count >= cap and total_selected < pool_size:
            continue
        category_counts[cat] = cat_count + 1
        selected.append(place)

    return selected


def _pace_multiplier(pace: str) -> int:
    return {"relaxed": 2, "balanced": 3, "packed": 5}.get(pace, 3)
