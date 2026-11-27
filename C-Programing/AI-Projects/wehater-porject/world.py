"""Live worldwide weather via the Open-Meteo API.

Free, no API key, no signup. Standard library only (urllib).

Used by app.py to fill in "today's conditions" for a chosen city, and to show
current temperatures around the world.
"""

import json
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.open-meteo.com/v1/forecast"
TIMEOUT = 15

# name, country, latitude, longitude
CITIES = [
    ("Ottawa (Barrhaven)", "Canada", 45.27, -75.75),
    ("Toronto", "Canada", 43.65, -79.38),
    ("Vancouver", "Canada", 49.28, -123.12),
    ("New York", "USA", 40.71, -74.01),
    ("Los Angeles", "USA", 34.05, -118.24),
    ("Mexico City", "Mexico", 19.43, -99.13),
    ("Sao Paulo", "Brazil", -23.55, -46.63),
    ("Buenos Aires", "Argentina", -34.60, -58.38),
    ("London", "UK", 51.51, -0.13),
    ("Paris", "France", 48.86, 2.35),
    ("Berlin", "Germany", 52.52, 13.40),
    ("Madrid", "Spain", 40.42, -3.70),
    ("Moscow", "Russia", 55.76, 37.62),
    ("Istanbul", "Turkey", 41.01, 28.98),
    ("Cairo", "Egypt", 30.04, 31.24),
    ("Lagos", "Nigeria", 6.52, 3.38),
    ("Nairobi", "Kenya", -1.29, 36.82),
    ("Cape Town", "South Africa", -33.92, 18.42),
    ("Dubai", "UAE", 25.20, 55.27),
    ("Mumbai", "India", 19.08, 72.88),
    ("Delhi", "India", 28.61, 77.21),
    ("Bangkok", "Thailand", 13.76, 100.50),
    ("Singapore", "Singapore", 1.35, 103.82),
    ("Beijing", "China", 39.90, 116.41),
    ("Shanghai", "China", 31.23, 121.47),
    ("Tokyo", "Japan", 35.68, 139.69),
    ("Seoul", "South Korea", 37.57, 126.98),
    ("Sydney", "Australia", -33.87, 151.21),
    ("Auckland", "New Zealand", -36.85, 174.76),
]

BY_NAME = {f"{name}, {country}": (name, country, lat, lon)
           for name, country, lat, lon in CITIES}

LABELS = list(BY_NAME)


def fetch(lat, lon):
    """Current conditions at a coordinate.

    Returns dict with temperature (C), humidity (%), wind (km/h), time (str).
    Raises RuntimeError with a readable message on any failure.
    """
    query = urllib.parse.urlencode({
        "latitude": f"{lat:.4f}",
        "longitude": f"{lon:.4f}",
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m",
    })
    url = f"{API}?{query}"
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT) as resp:
            payload = json.load(resp)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"API returned HTTP {e.code}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"network error: {e.reason}") from e
    except (TimeoutError, OSError) as e:
        raise RuntimeError(f"connection failed: {e}") from e
    except json.JSONDecodeError as e:
        raise RuntimeError("API returned malformed JSON") from e

    cur = payload.get("current")
    if not isinstance(cur, dict):
        raise RuntimeError("API response had no 'current' block")

    try:
        return {
            "temperature": float(cur["temperature_2m"]),
            "humidity": float(cur["relative_humidity_2m"]),
            "wind": float(cur["wind_speed_10m"]),
            "time": str(cur.get("time", "")),
        }
    except (KeyError, TypeError, ValueError) as e:
        raise RuntimeError(f"API response missing a field: {e}") from e


def fetch_city(label):
    """Current conditions for a label from LABELS."""
    if label not in BY_NAME:
        raise RuntimeError(f"unknown city: {label}")
    _, _, lat, lon = BY_NAME[label]
    return fetch(lat, lon)


def fetch_many(labels, on_result=None):
    """Fetch several cities. Returns {label: dict-or-None} plus {label: error}.

    Never raises: a failing city is recorded and the rest still return.
    """
    ok, errors = {}, {}
    for label in labels:
        try:
            ok[label] = fetch_city(label)
        except RuntimeError as e:
            errors[label] = str(e)
        if on_result:
            on_result(label, ok.get(label), errors.get(label))
    return ok, errors


if __name__ == "__main__":
    ok, errors = fetch_many(LABELS)
    print(f"{'city':<28}{'temp':>8}{'RH':>7}{'wind':>9}")
    for label in LABELS:
        r = ok.get(label)
        if r:
            print(f"{label:<28}{r['temperature']:>7.1f}C{r['humidity']:>6.0f}%{r['wind']:>7.1f}")
        else:
            print(f"{label:<28}  failed: {errors.get(label)}")
    print(f"\n{len(ok)} ok, {len(errors)} failed")
