"""Static configuration: forecast points, models, thresholds."""

TIMEZONE = "Europe/Zurich"
FORECAST_DAYS = 16

# Forecast points. Elevation is passed to Open-Meteo, which then corrects
# temperature for the real height instead of the model's smoothed terrain.
POINTS = [
    {"id": "klosters", "name": "Klosters village", "lat": 46.869, "lon": 9.880, "elev": 1190},
    {"id": "davos", "name": "Davos Platz", "lat": 46.795, "lon": 9.821, "elev": 1560},
    {"id": "jakobshorn", "name": "Jakobshorn", "lat": 46.772, "lon": 9.851, "elev": 2590},
    {"id": "parsenn", "name": "Weissfluhjoch / Parsenn", "lat": 46.833, "lon": 9.806, "elev": 2660},
]
SUMMIT = "parsenn"   # point used for avalanche indicators and headline
VILLAGE = "davos"    # point used for rain-on-snow check

# Ensemble models on Open-Meteo's ensemble API.
# weight: relative trust in the multi-model blend (per model, not per member).
MODELS = [
    {"id": "meteoswiss_icon_ch1", "name": "MeteoSwiss ICON-CH1-EPS", "weight": 2.0},
    {"id": "meteoswiss_icon_ch2", "name": "MeteoSwiss ICON-CH2-EPS", "weight": 2.0},
    {"id": "icon_seamless", "name": "DWD ICON-EPS", "weight": 1.0},
    {"id": "ecmwf_ifs025", "name": "ECMWF IFS ENS", "weight": 1.5},
    {"id": "ecmwf_aifs025", "name": "ECMWF AIFS ENS", "weight": 1.0},
    {"id": "gfs025", "name": "NOAA GEFS", "weight": 0.5},
]
# Models whose 700/500 hPa fields drive the weather-pattern classification.
PATTERN_MODELS = ["ecmwf_ifs025", "ecmwf_aifs025"]

HOURLY_VARS = [
    "precipitation",
    "temperature_2m",
    "wind_speed_700hPa",
    "wind_direction_700hPa",
    "geopotential_height_500hPa",
]

# Daily new-snow thresholds (cm) for probabilities.
THRESHOLDS = [1, 10, 20, 30, 50]

# SLF warning regions covering Davos Klosters.
SLF_REGIONS = {
    "CH-5123": "Davos",
    "CH-5112": "Southern Prättigau (Klosters)",
    "CH-5111": "Northern Prättigau",
    "CH-5113": "Western Silvretta",
}
SLF_BULLETIN_URL = "https://aws.slf.ch/api/bulletin/caaml/en/json"
SLF_BULLETIN_URL_LANG = "https://aws.slf.ch/api/bulletin/caaml/{lang}/json"
ENSEMBLE_URL = "https://ensemble-api.open-meteo.com/v1/ensemble"
