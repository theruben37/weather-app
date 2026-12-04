from time import time

import requests
from flask import Flask, jsonify, request
from flask_cors import CORS

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
CURRENT_FIELDS = {
    "temp": "temperature_2m",
    "windspeed": "wind_speed_10m",
    "weathercode": "weather_code",
    "feels_like": "apparent_temperature",
    "humidity": "relative_humidity_2m",
    "wind_direction": "wind_direction_10m",
    "gusts": "wind_gusts_10m",
    "visibility_m": "visibility",
    "cloud_cover": "cloud_cover",
    "is_day": "is_day",
}
DAILY_FIELDS = {
    "high": "temperature_2m_max",
    "low": "temperature_2m_min",
    "sunrise": "sunrise",
    "sunset": "sunset",
}

app = Flask(__name__)
CORS(app)


@app.route("/api/weather")
def weather_route():
    city = request.args.get("city")

    if not city:
        return jsonify({"error": "city is required"}), 400

    try:
        r1 = requests.get(
            GEOCODING_URL,
            params={"name": city, "count": 1},
            timeout=5,
        )
        r1.raise_for_status()
    except requests.exceptions.RequestException:
        return jsonify({"error": "geocoding service unavailable"}), 502

    results = r1.json().get("results")
    if not results:
        return jsonify({"error": "city not found"}), 404

    place = results[0]

    try:
        r2 = requests.get(
            FORECAST_URL,
            params={
                "latitude": place["latitude"],
                "longitude": place["longitude"],
                "current": ",".join(CURRENT_FIELDS.values()),
                "daily": ",".join(DAILY_FIELDS.values()),
                "hourly": "precipitation_probability",
                "timezone": "auto",
                "timeformat": "unixtime",
                "forecast_days": 2,
            },
            timeout=5,
        )
        r2.raise_for_status()
        forecast = r2.json()
        current = forecast["current"]
        if not isinstance(current, dict):
            return jsonify({"error": "weather service unavailable"}), 502
    except (requests.exceptions.RequestException, KeyError, TypeError):
        return jsonify({"error": "weather service unavailable"}), 502

    now = int(time())
    hourly = forecast.get("hourly") or {}
    daily = forecast.get("daily") or {}
    # Open-Meteo timestamps the probability at the end of its hour.
    # Use the first forecast hour that starts at or after the search time.
    precipitation_chance = next((
        probability
        for end, probability in zip(
            hourly.get("time") or [], hourly.get("precipitation_probability") or []
        )
        if end >= now + 3600
    ), None)

    return jsonify({
        "city": place["name"],
        "country": place.get("country"),
        "search_time": now,
        "timezone": forecast.get("timezone"),
        "precipitation_chance": precipitation_chance,
        **{field: current.get(variable) for field, variable in CURRENT_FIELDS.items()},
        **{
            field: next(iter(daily.get(variable) or []), None)
            for field, variable in DAILY_FIELDS.items()
        },
    })


if __name__ == "__main__":
    app.run(port=5000, debug=True)
