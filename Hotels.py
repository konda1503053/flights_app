"""Hotel search - uses SerpApi Google Hotels when SERPAPI_API_KEY is set, otherwise mock data."""

DEFAULT_CITY = "Dallas"

import hashlib
import os
import random
import re
from datetime import datetime

import requests


CITIES = {
    "Dallas": "Dallas, Texas",
    "New York": "New York, New York",
    "Los Angeles": "Los Angeles, California",
    "Chicago": "Chicago, Illinois",
    "Las Vegas": "Las Vegas, Nevada",
    "Orlando": "Orlando, Florida",
    "Miami": "Miami, Florida",
    "San Francisco": "San Francisco, California",
    "Seattle": "Seattle, Washington",
    "Boston": "Boston, Massachusetts",
    "Denver": "Denver, Colorado",
    "Atlanta": "Atlanta, Georgia",
    "London": "London, United Kingdom",
    "Paris": "Paris, France",
    "Tokyo": "Tokyo, Japan",
    "Dubai": "Dubai, United Arab Emirates",
    "Singapore": "Singapore",
    "Cancun": "Cancun, Mexico",
}

HOTEL_CHAINS = [
    {"name": "Marriott", "color": "#8c1d40"},
    {"name": "Hilton", "color": "#104c97"},
    {"name": "Hyatt", "color": "#5f7f95"},
    {"name": "Westin", "color": "#4d675a"},
    {"name": "Sheraton", "color": "#263b5e"},
    {"name": "Embassy Suites", "color": "#6f4e7c"},
    {"name": "Holiday Inn", "color": "#0f7b45"},
    {"name": "Aloft", "color": "#d13f60"},
    {"name": "Renaissance", "color": "#5b3a29"},
    {"name": "Fairfield Inn", "color": "#cf6d17"},
    {"name": "Residence Inn", "color": "#486b85"},
    {"name": "Independent", "color": "#5f6368"},
]

AMENITIES = [
    "Free Wi-Fi",
    "Breakfast included",
    "Pool",
    "Fitness center",
    "Parking",
    "Pet friendly",
    "Airport shuttle",
    "Restaurant",
    "Spa",
    "Kitchenette",
]

HOTEL_CLASSES = {
    "budget": {"label": "Budget", "min_stars": 2, "max_stars": 3, "price_mult": 0.75},
    "standard": {"label": "Standard", "min_stars": 3, "max_stars": 4, "price_mult": 1.0},
    "upscale": {"label": "Upscale", "min_stars": 4, "max_stars": 5, "price_mult": 1.45},
    "luxury": {"label": "Luxury", "min_stars": 5, "max_stars": 5, "price_mult": 2.1},
}

SERPAPI_URL = "https://serpapi.com/search.json"


def _nights(check_in: str, check_out: str) -> int:
    start = datetime.strptime(check_in, "%Y-%m-%d")
    end = datetime.strptime(check_out, "%Y-%m-%d")
    return max(1, (end - start).days)


def _seed(city: str, check_in: str, check_out: str) -> int:
    key = f"{city}-{check_in}-{check_out}"
    return int(hashlib.md5(key.encode()).hexdigest(), 16) % (2**31)


def _extract_price(value) -> int | None:
    if isinstance(value, (int, float)):
        return round(value)
    if not isinstance(value, str):
        return None
    match = re.search(r"[\d,]+", value)
    if not match:
        return None
    return int(match.group(0).replace(",", ""))


def _tag_badges(hotels: list[dict]) -> None:
    if not hotels:
        return
    for hotel in hotels:
        hotel["badges"] = []

    best = min(hotels, key=lambda h: h["nightly_rate"] * 0.55 - h["rating"] * 60)
    cheapest = min(hotels, key=lambda h: h["nightly_rate"])
    top_rated = max(hotels, key=lambda h: h["rating"])

    best["badges"].append("Best")
    if cheapest is not best:
        cheapest["badges"].append("Cheapest")
    if top_rated is not best and top_rated is not cheapest:
        top_rated["badges"].append("Top rated")


def _hotel_class_for(stars: int) -> str:
    if stars <= 2:
        return "Budget"
    if stars == 3:
        return "Standard"
    if stars == 4:
        return "Upscale"
    return "Luxury"


def _search_serpapi(
    city: str,
    check_in: str,
    check_out: str,
    guests: int,
    rooms: int,
    hotel_class: str,
) -> list[dict]:
    params = {
        "engine": "google_hotels",
        "q": CITIES.get(city, city),
        "check_in_date": check_in,
        "check_out_date": check_out,
        "adults": guests,
        "rooms": rooms,
        "currency": "USD",
        "gl": "us",
        "hl": "en",
        "api_key": os.environ["SERPAPI_API_KEY"],
    }

    class_config = HOTEL_CLASSES.get(hotel_class)
    if class_config:
        params["hotel_class"] = ",".join(str(i) for i in range(class_config["min_stars"], class_config["max_stars"] + 1))

    resp = requests.get(SERPAPI_URL, params=params, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    nights = _nights(check_in, check_out)
    hotels = []
    for i, item in enumerate(data.get("properties", [])[:15]):
        nightly_rate = _extract_price((item.get("rate_per_night") or {}).get("lowest"))
        if nightly_rate is None:
            nightly_rate = _extract_price(item.get("price"))
        if nightly_rate is None:
            continue

        stars = round(float(item.get("extracted_hotel_class") or item.get("hotel_class") or 3))
        rating = round(float(item.get("overall_rating") or item.get("rating") or 0), 1)
        reviews = int(item.get("reviews") or 0)
        amenities = item.get("amenities") or []

        hotels.append({
            "id": i,
            "name": item.get("name", "Hotel"),
            "chain": item.get("type", "Hotel"),
            "chain_color": "#1a73e8",
            "city": CITIES.get(city, city),
            "neighborhood": item.get("nearby_places", [{}])[0].get("name", "Central area") if item.get("nearby_places") else "Central area",
            "stars": stars,
            "hotel_class": _hotel_class_for(stars),
            "rating": rating,
            "reviews": reviews,
            "amenities": amenities[:5],
            "nightly_rate": nightly_rate,
            "total_price": nightly_rate * nights * rooms,
            "nights": nights,
            "rooms": rooms,
            "booking_link": item.get("link", ""),
            "thumbnail": item.get("thumbnail", ""),
            "source": "live",
        })

    _tag_badges(hotels)
    return hotels


def _search_mock(
    city: str,
    check_in: str,
    check_out: str,
    guests: int,
    rooms: int,
    hotel_class: str,
) -> list[dict]:
    rng = random.Random(_seed(city, check_in, check_out))
    nights = _nights(check_in, check_out)
    n = rng.randint(7, 13)
    class_config = HOTEL_CLASSES.get(hotel_class, HOTEL_CLASSES["standard"])
    base_rate = rng.randint(95, 210) * class_config["price_mult"]

    neighborhoods = [
        "Downtown",
        "City Center",
        "Arts District",
        "Uptown",
        "Near airport",
        "Historic District",
        "Waterfront",
        "Convention Center",
    ]

    hotels = []
    for i in range(n):
        chain = rng.choice(HOTEL_CHAINS)
        stars = rng.randint(class_config["min_stars"], class_config["max_stars"])
        rating = round(rng.uniform(3.6, 4.9), 1)
        reviews = rng.randint(120, 3200)
        nightly_rate = round(base_rate * rng.uniform(0.72, 1.45) * (1 + (stars - 3) * 0.18))
        selected_amenities = rng.sample(AMENITIES, rng.randint(4, 6))

        hotels.append({
            "id": i,
            "name": f"{chain['name']} {rng.choice(neighborhoods)}",
            "chain": chain["name"],
            "chain_color": chain["color"],
            "city": CITIES.get(city, city),
            "neighborhood": rng.choice(neighborhoods),
            "stars": stars,
            "hotel_class": _hotel_class_for(stars),
            "rating": rating,
            "reviews": reviews,
            "amenities": selected_amenities,
            "nightly_rate": nightly_rate,
            "total_price": nightly_rate * nights * rooms,
            "nights": nights,
            "rooms": rooms,
            "booking_link": "",
            "thumbnail": "",
            "source": "mock",
        })

    _tag_badges(hotels)
    return hotels


def search_hotels(
    city: str,
    check_in: str,
    check_out: str,
    guests: int,
    rooms: int = 1,
    hotel_class: str = "standard",
) -> list[dict]:
    """Return hotel offers for the given stay."""
    if os.environ.get("SERPAPI_API_KEY"):
        try:
            return _search_serpapi(city, check_in, check_out, guests, rooms, hotel_class)
        except Exception as e:
            print(f"[SerpApi] error: {e} - falling back to mock hotel data")

    return _search_mock(city, check_in, check_out, guests, rooms, hotel_class)
