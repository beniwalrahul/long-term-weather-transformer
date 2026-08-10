from datetime import date, timedelta
from functools import lru_cache

import requests
from flask import Flask, jsonify, request
from flask_cors import CORS

from ml_model import transformer_forecast

app = Flask(__name__)
CORS(app)

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"


def get_json(url, params):
    response = requests.get(url, params=params, timeout=30)
    response.raise_for_status()
    return response.json()


def weather_description(code):
    codes = {
        0: "Clear sky",
        1: "Mainly clear",
        2: "Partly cloudy",
        3: "Overcast",
        45: "Fog",
        48: "Rime fog",
        51: "Light drizzle",
        53: "Moderate drizzle",
        55: "Dense drizzle",
        61: "Light rain",
        63: "Moderate rain",
        65: "Heavy rain",
        71: "Light snow",
        73: "Moderate snow",
        75: "Heavy snow",
        80: "Rain showers",
        81: "Moderate showers",
        82: "Violent showers",
        95: "Thunderstorm",
        96: "Thunderstorm + hail",
        99: "Thunderstorm + heavy hail",
    }
    return codes.get(code, "Weather")


def icon_for(code):
    if code == 0:
        return "☀️"
    if code in (1, 2):
        return "🌤️"
    if code == 3:
        return "☁️"
    if code in (45, 48):
        return "🌫️"
    if code in (51, 53, 55, 61, 63, 65, 80, 81, 82):
        return "🌧️"
    if code in (95, 96, 99):
        return "⛈️"
    if code in (71, 73, 75):
        return "🌨️"
    return "🌦️"


def parse_location(data):
    if not data.get("results"):
        return None
    x = data["results"][0]
    return parse_location_item(x)


def parse_location_item(x):
    return {
        "name": x.get("name"),
        "country": x.get("country"),
        "admin1": x.get("admin1"),
        "latitude": x.get("latitude"),
        "longitude": x.get("longitude"),
        "timezone": x.get("timezone", "auto"),
    }


@lru_cache(maxsize=64)
def geocode(place):
    data = get_json(GEOCODING_URL, {
        "name": place,
        "count": 1,
        "language": "en",
        "countryCode": "IN",
        "format": "json",
    })
    return parse_location(data)


@app.get("/api/health")
def health():
    return jsonify({"ok": True, "service": "weather-transformer"})


@app.get("/api/search/suggestions")
def search_suggestions():
    q = request.args.get("q", "").strip()
    if len(q) < 2:
        return jsonify([])

    try:
        data = get_json(GEOCODING_URL, {
            "name": q,
            "count": 100,
            "language": "en",
            "countryCode": "IN",
            "format": "json",
        })
        return jsonify([parse_location_item(x) for x in data.get("results", [])])
    except requests.RequestException:
        return jsonify([])


@app.get("/api/search")
def search():
    q = request.args.get("q", "").strip()
    if not q:
        return jsonify({"error": "Enter a place name."}), 400
    location = geocode(q)
    if not location:
        return jsonify({"error": "Location not found."}), 404
    return jsonify(location)


@app.get("/api/weather")
def weather():
    try:
        lat = float(request.args["lat"])
        lon = float(request.args["lon"])
        tz = request.args.get("timezone", "auto")

        params = {
            "latitude": lat,
            "longitude": lon,
            "timezone": tz,
            "forecast_days": 14,
            "current": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m",
            "daily": ",".join([
                "weather_code",
                "temperature_2m_max",
                "temperature_2m_min",
                "precipitation_sum",
                "precipitation_probability_max",
                "wind_speed_10m_max",
            ]),
        }
        forecast = get_json(FORECAST_URL, params)

        daily = forecast["daily"]
        fourteen = []
        for i, d in enumerate(daily["time"]):
            code = daily["weather_code"][i]
            fourteen.append({
                "date": d,
                "icon": icon_for(code),
                "condition": weather_description(code),
                "max": daily["temperature_2m_max"][i],
                "min": daily["temperature_2m_min"][i],
                "mean": round(
                    (daily["temperature_2m_max"][i] + daily["temperature_2m_min"][i]) / 2,
                    1
                ),
                "rain": daily["precipitation_sum"][i],
                "rainChance": daily["precipitation_probability_max"][i],
                "wind": daily["wind_speed_10m_max"][i],
            })

        end = date.today() - timedelta(days=1)
        start = end - timedelta(days=899)

        archive = get_json(ARCHIVE_URL, {
            "latitude": lat,
            "longitude": lon,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "timezone": tz,
            "daily": ",".join([
                "temperature_2m_mean",
                "temperature_2m_min",
                "temperature_2m_max",
                "precipitation_sum",
                "relative_humidity_2m_mean",
                "wind_speed_10m_mean",
            ]),
        })

        historical = []
        ad = archive.get("daily", {})
        for i, d in enumerate(ad.get("time", [])):
            row = {"date": d}
            for key in [
                "temperature_2m_mean",
                "temperature_2m_min",
                "temperature_2m_max",
                "precipitation_sum",
                "relative_humidity_2m_mean",
                "wind_speed_10m_mean",
            ]:
                value = ad.get(key, [None] * len(ad.get("time", [])))[i]
                if value is not None:
                    row[key] = value
            if len(row) == 7:
                try:
                    if all(value == value and abs(float(value)) != float("inf")
                           for key, value in row.items() if key != "date"):
                        historical.append(row)
                except (TypeError, ValueError):
                    pass

        if len(historical) < 40:
            raise RuntimeError(
                f"Only {len(historical)} usable historical weather rows were returned. "
                "Please check your internet connection and try again."
            )

        ml_rows = transformer_forecast(historical[-900:], horizon=14)

        def mean(rows, key):
            vals = []
            for r in rows:
                value = r.get(key)
                try:
                    value = float(value)
                    if value == value and abs(value) != float("inf"):
                        vals.append(value)
                except (TypeError, ValueError):
                    pass
            return round(sum(vals) / len(vals), 1) if vals else None

        recent30 = historical[-30:]
        recent60 = historical[-60:]
        historical_30 = {
            "days": 30,
            "avgTemp": mean(recent30, "temperature_2m_mean"),
            "minTemp": mean(recent30, "temperature_2m_min"),
            "maxTemp": mean(recent30, "temperature_2m_max"),
            "rain": mean(recent30, "precipitation_sum"),
            "humidity": mean(recent30, "relative_humidity_2m_mean"),
            "wind": mean(recent30, "wind_speed_10m_mean"),
        }
        historical_60 = {
            "days": 60,
            "avgTemp": mean(recent60, "temperature_2m_mean"),
            "minTemp": mean(recent60, "temperature_2m_min"),
            "maxTemp": mean(recent60, "temperature_2m_max"),
            "rain": mean(recent60, "precipitation_sum"),
            "humidity": mean(recent60, "relative_humidity_2m_mean"),
            "wind": mean(recent60, "wind_speed_10m_mean"),
        }

        ml_summary = {
            "avgTemp": round(sum(x["temperature_2m_mean"] for x in ml_rows) / len(ml_rows), 1),
            "avgRain": round(sum(x["precipitation_sum"] for x in ml_rows) / len(ml_rows), 1),
        }

        return jsonify({
            "location": {
                "latitude": lat,
                "longitude": lon,
                "timezone": forecast.get("timezone"),
            },
            "current": {
                "temperature": forecast["current"]["temperature_2m"],
                "humidity": forecast["current"]["relative_humidity_2m"],
                "apparent": forecast["current"]["apparent_temperature"],
                "rain": forecast["current"]["precipitation"],
                "wind": forecast["current"]["wind_speed_10m"],
                "condition": weather_description(forecast["current"]["weather_code"]),
                "icon": icon_for(forecast["current"]["weather_code"]),
            },
            "forecast14": fourteen,
            "transformer14": ml_rows,
            "transformerSummary": ml_summary,
            "average30": historical_30,
            "average60": historical_60,
            "dataNote": "14-day operational forecast + Transformer ML forecast + historical average outlooks.",
        })
    except requests.RequestException as exc:
        return jsonify({"error": f"Weather service request failed: {exc}"}), 502
    except Exception as exc:
        app.logger.exception("Weather request failed")
        return jsonify({
            "error": f"Weather processing failed: {type(exc).__name__}: {exc}"
        }), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
