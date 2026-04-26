"""Flight search — uses Tequila (Kiwi.com) API when TEQUILA_API_KEY is set, otherwise mock data."""

DEFAULT_AIRPORT = "DFW"

import hashlib
import os
import random
import requests
from datetime import datetime, timedelta

AIRLINES = [
    {"code": "DL", "name": "Delta Air Lines", "color": "#E31837"},
    {"code": "AA", "name": "American Airlines", "color": "#0078D2"},
    {"code": "UA", "name": "United Airlines", "color": "#003580"},
    {"code": "WN", "name": "Southwest Airlines", "color": "#F5830D"},
    {"code": "B6", "name": "JetBlue Airways", "color": "#003876"},
    {"code": "AS", "name": "Alaska Airlines", "color": "#01426A"},
    {"code": "NK", "name": "Spirit Airlines", "color": "#FFD700"},
    {"code": "F9", "name": "Frontier Airlines", "color": "#00A550"},
    {"code": "BA", "name": "British Airways", "color": "#075AAA"},
    {"code": "LH", "name": "Lufthansa", "color": "#05164D"},
    {"code": "AF", "name": "Air France", "color": "#002157"},
    {"code": "EK", "name": "Emirates", "color": "#D71921"},
    {"code": "QR", "name": "Qatar Airways", "color": "#5C0632"},
    {"code": "SQ", "name": "Singapore Airlines", "color": "#F0A500"},
    {"code": "NH", "name": "All Nippon Airways", "color": "#13448C"},
]

_AIRLINE_MAP = {a["code"]: a for a in AIRLINES}

AIRPORTS = {
    "JFK": "New York (JFK)",
    "LAX": "Los Angeles (LAX)",
    "ORD": "Chicago O'Hare (ORD)",
    "DFW": "Dallas/Fort Worth (DFW)",
    "ATL": "Atlanta (ATL)",
    "DEN": "Denver (DEN)",
    "SFO": "San Francisco (SFO)",
    "SEA": "Seattle (SEA)",
    "MIA": "Miami (MIA)",
    "BOS": "Boston (BOS)",
    "LAS": "Las Vegas (LAS)",
    "MCO": "Orlando (MCO)",
    "PHX": "Phoenix (PHX)",
    "CLT": "Charlotte (CLT)",
    "EWR": "Newark (EWR)",
    "LHR": "London Heathrow (LHR)",
    "CDG": "Paris Charles de Gaulle (CDG)",
    "NRT": "Tokyo Narita (NRT)",
    "SYD": "Sydney (SYD)",
    "DXB": "Dubai (DXB)",
    "FRA": "Frankfurt (FRA)",
    "AMS": "Amsterdam (AMS)",
    "ICN": "Seoul Incheon (ICN)",
    "SIN": "Singapore (SIN)",
    "CUN": "Cancun (CUN)",
}

HOTEL_CITY_BY_AIRPORT = {
    "JFK": "New York",
    "LAX": "Los Angeles",
    "ORD": "Chicago",
    "DFW": "Dallas",
    "ATL": "Atlanta",
    "DEN": "Denver",
    "SFO": "San Francisco",
    "SEA": "Seattle",
    "MIA": "Miami",
    "BOS": "Boston",
    "LAS": "Las Vegas",
    "MCO": "Orlando",
    "EWR": "New York",
    "LHR": "London",
    "CDG": "Paris",
    "NRT": "Tokyo",
    "DXB": "Dubai",
    "SIN": "Singapore",
    "CUN": "Cancun",
}

INTL_CODES = {"LHR", "CDG", "NRT", "SYD", "DXB", "FRA", "AMS", "ICN", "SIN"}

CABIN_MULTIPLIERS = {"economy": 1.0, "premium_economy": 1.8, "business": 4.5, "first": 9.0}
CABIN_TEQUILA = {"economy": "M", "premium_economy": "W", "business": "C", "first": "F"}

STOPS_LABELS = {0: "Nonstop", 1: "1 stop", 2: "2 stops"}
STOPS_COLORS = {0: "nonstop", 1: "one-stop", 2: "two-stop"}

TEQUILA_URL = "https://api.tequila.kiwi.com/v2/search"


# ── helpers ──────────────────────────────────────────────────────────────────

def _fmt_duration(minutes: int) -> str:
    h, m = divmod(minutes, 60)
    return f"{h}h {m}m" if m else f"{h}h"


def _to_tequila_date(iso_date: str) -> str:
    """YYYY-MM-DD → dd/mm/YYYY"""
    return datetime.strptime(iso_date, "%Y-%m-%d").strftime("%d/%m/%Y")


def _airline_for_code(code: str) -> dict:
    return _AIRLINE_MAP.get(code, {"code": code, "name": code, "color": "#5f6368"})


def _tag_badges(flights: list[dict]) -> None:
    if not flights:
        return
    for f in flights:
        f["badges"] = []
    best = min(flights, key=lambda f: f["price"] * 0.6 + f["duration_minutes"] * 0.4)
    cheapest = min(flights, key=lambda f: f["price"])
    fastest = min(flights, key=lambda f: f["duration_minutes"])
    best["badges"].append("Best")
    if cheapest is not best:
        cheapest["badges"].append("Cheapest")
    if fastest is not best and fastest is not cheapest:
        fastest["badges"].append("Fastest")


# ── Tequila (Kiwi.com) ────────────────────────────────────────────────────────

def _search_tequila(
    origin: str,
    destination: str,
    departure_date: str,
    return_date: str | None,
    passengers: int,
    cabin: str,
) -> list[dict]:
    params = {
        "fly_from": origin,
        "fly_to": destination,
        "date_from": _to_tequila_date(departure_date),
        "date_to": _to_tequila_date(departure_date),
        "adults": passengers,
        "selected_cabins": CABIN_TEQUILA.get(cabin, "M"),
        "curr": "USD",
        "limit": 15,
        "max_stopovers": 2,
        "sort": "price",
    }

    if return_date:
        ret = _to_tequila_date(return_date)
        params["return_from"] = ret
        params["return_to"] = ret

    resp = requests.get(
        TEQUILA_URL,
        params=params,
        headers={"apikey": os.environ["TEQUILA_API_KEY"]},
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()

    flights = []
    for i, offer in enumerate(data.get("data", [])):
        route = offer["route"]
        first_seg = route[0]
        last_seg = route[-1]

        dep_time = first_seg["local_departure"][11:16]
        arr_time = last_seg["local_arrival"][11:16]

        duration_minutes = (offer.get("duration") or {}).get("departure", 0) // 60

        stops = len(route) - 1
        if stops == 1:
            layover = route[0]["flyTo"]
        elif stops > 1:
            layover = f"{stops} layovers"
        else:
            layover = ""

        airline_code = first_seg["airline"]
        flight_num = f"{airline_code}{first_seg['flight_no']}"

        price = round(float(offer["price"]))

        flights.append({
            "id": i,
            "airline": _airline_for_code(airline_code),
            "flight_number": flight_num,
            "departure": dep_time,
            "arrival": arr_time,
            "duration": _fmt_duration(duration_minutes),
            "duration_minutes": duration_minutes,
            "stops": stops,
            "stops_label": STOPS_LABELS.get(stops, f"{stops} stops"),
            "stops_class": STOPS_COLORS.get(stops, "two-stop"),
            "layover": layover,
            "price": price,
            "price_per_person": round(price / passengers),
            "co2": round(duration_minutes / 60 * 95),
            "booking_link": offer.get("deep_link", ""),
            "source": "live",
        })

    _tag_badges(flights)
    return flights


# ── mock fallback ─────────────────────────────────────────────────────────────

def _seed(origin: str, dest: str, date: str) -> int:
    key = f"{origin}-{dest}-{date}"
    return int(hashlib.md5(key.encode()).hexdigest(), 16) % (2**31)


def _search_mock(
    origin: str,
    destination: str,
    departure_date: str,
    passengers: int,
    cabin: str,
) -> list[dict]:
    rng = random.Random(_seed(origin, destination, departure_date))
    n = rng.randint(6, 12)
    intl = (origin in INTL_CODES) or (destination in INTL_CODES)
    base_price = rng.randint(280, 520) if not intl else rng.randint(650, 1400)
    cabin_mult = CABIN_MULTIPLIERS.get(cabin, 1.0)
    depart_hours = sorted(rng.sample(range(6, 23), min(n, 17)))

    flights = []
    for i in range(n):
        airline = rng.choice(AIRLINES)
        dep_hour = depart_hours[i % len(depart_hours)]
        dep_min = rng.choice([0, 15, 30, 45])
        dep_time = f"{dep_hour:02d}:{dep_min:02d}"

        base_dur = rng.randint(480, 900) if intl else rng.randint(150, 360)
        duration = base_dur + rng.randint(-30, 60)
        t = datetime.strptime(dep_time, "%H:%M") + timedelta(minutes=duration)
        arr_time = t.strftime("%H:%M")

        stops = rng.choices([0, 1, 2], weights=[50, 35, 15])[0]
        layover_airports = [a for a in list(AIRPORTS.keys())[:15] if a not in (origin, destination)]
        layover = rng.choice(layover_airports) if stops == 1 else ("2 layovers" if stops == 2 else "")

        price = round(base_price * cabin_mult * rng.uniform(0.8, 1.3) * (1 - stops * 0.12) * passengers)

        flights.append({
            "id": i,
            "airline": airline,
            "flight_number": f"{airline['code']}{rng.randint(100, 9999)}",
            "departure": dep_time,
            "arrival": arr_time,
            "duration": _fmt_duration(duration),
            "duration_minutes": duration,
            "stops": stops,
            "stops_label": STOPS_LABELS[stops],
            "stops_class": STOPS_COLORS[stops],
            "layover": layover,
            "price": price,
            "price_per_person": round(price / passengers),
            "co2": round((duration / 60) * rng.uniform(85, 115)),
            "booking_link": "",
            "source": "mock",
        })

    _tag_badges(flights)
    return flights


# ── public entry point ────────────────────────────────────────────────────────

def search_flights(
    origin: str,
    destination: str,
    departure_date: str,
    return_date: str | None,
    passengers: int,
    cabin: str,
) -> list[dict]:
    if os.environ.get("TEQUILA_API_KEY"):
        try:
            return _search_tequila(origin, destination, departure_date, return_date, passengers, cabin)
        except Exception as e:
            print(f"[Tequila] error: {e} — falling back to mock data")

    return _search_mock(origin, destination, departure_date, passengers, cabin)
