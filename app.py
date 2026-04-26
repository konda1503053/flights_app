"""Flask backend for the Flights app."""

from flask import Flask, jsonify, render_template, request

from flights import AIRPORTS, DEFAULT_AIRPORT, HOTEL_CITY_BY_AIRPORT, search_flights
from Hotels import CITIES, DEFAULT_CITY, search_hotels

app = Flask(__name__)


@app.route("/")
def index():
    airports = sorted(AIRPORTS.items(), key=lambda x: x[1])
    cities = sorted(CITIES.items(), key=lambda x: x[1])
    return render_template(
        "index.html",
        airports=airports,
        default_airport=DEFAULT_AIRPORT,
        hotel_city_by_airport=HOTEL_CITY_BY_AIRPORT,
        cities=cities,
        default_city=DEFAULT_CITY,
    )


@app.route("/search")
def search():
    origin = request.args.get("origin", "").upper()
    destination = request.args.get("destination", "").upper()
    departure_date = request.args.get("departure_date", "")
    return_date = request.args.get("return_date") or None
    passengers = max(1, min(9, int(request.args.get("passengers", 1))))
    cabin = request.args.get("cabin", "economy")

    if not origin or not destination or not departure_date:
        return jsonify({"error": "Missing required fields"}), 400

    if origin == destination:
        return jsonify({"error": "Origin and destination must be different"}), 400

    results = search_flights(origin, destination, departure_date, return_date, passengers, cabin)
    return jsonify({"flights": results, "count": len(results)})


@app.route("/hotels/search")
def hotel_search():
    city = request.args.get("city", "")
    check_in = request.args.get("check_in", "")
    check_out = request.args.get("check_out", "")
    guests = max(1, min(9, int(request.args.get("guests", 1))))
    rooms = max(1, min(5, int(request.args.get("rooms", 1))))
    hotel_class = request.args.get("hotel_class", "standard")

    if not city or not check_in or not check_out:
        return jsonify({"error": "Missing required fields"}), 400

    if check_out <= check_in:
        return jsonify({"error": "Check-out date must be after check-in date"}), 400

    results = search_hotels(city, check_in, check_out, guests, rooms, hotel_class)
    return jsonify({"hotels": results, "count": len(results)})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
