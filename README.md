# ⛽ Fuel Route Optimization API

A Django REST API that helps drivers plan cost-effective road trips across the USA by finding the cheapest fuel stops along any route. Built with Django REST Framework, SQLite, and integrated with OpenRouteService and Nominatim APIs.

---

## 📋 Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [API Endpoints](#api-endpoints)
- [How It Works](#how-it-works)
- [Design Decisions](#design-decisions)
- [Future Improvements](#future-improvements)

---

## Overview

This API takes a start and end location within the USA and returns:
- The full driving route as GeoJSON (renderable on any map)
- Optimal fuel stops along the route based on cheapest prices
- Total fuel cost for the trip

The vehicle is assumed to have a **500 mile maximum range** and achieves **10 miles per gallon**. Fuel prices are sourced from a dataset of **8,000+ real US truck stops**.

---

## Features

- 📍 Geocode any US city/address to coordinates
- 🗺️ Full driving route with GeoJSON geometry
- ⛽ Cheapest fuel stop every 400 miles (100 mile safety buffer)
- 💰 Total fuel cost calculation based on real prices
- 🚀 Fast responses — fuel lookup is pure DB query, no extra API calls
- 🇺🇸 Filters Canadian stations automatically, US only
- 🔁 Handles duplicate station entries in source data

---

## Tech Stack

| Layer | Technology |
|---|---|
| Framework | Django 4.2, Django REST Framework |
| Database | SQLite |
| Data Processing | pandas |
| Routing API | OpenRouteService (free tier) |
| Geocoding API | Nominatim / OpenStreetMap (free, no key) |
| Language | Python 3.x |

---

## Project Structure

```
fuel_route_api/
├── core/                          # Django project config
│   ├── settings.py                # Settings including ORS API key
│   ├── urls.py                    # Root URL configuration
│   └── wsgi.py
├── api/                           # Main application
│   ├── management/
│   │   └── commands/
│   │       └── load_stations.py   # CSV → SQLite import command
│   ├── migrations/                # Database migrations
│   ├── models.py                  # FuelStation model
│   ├── serializers.py             # DRF serializers
│   ├── views.py                   # Route planning logic
│   └── urls.py                    # API URL routes
├── fuel-prices-assessment.csv     # Source fuel price data (8151 stations)
├── db.sqlite3                     # SQLite database (auto-created)
├── manage.py
└── requirements.txt
```

---

## Getting Started

### Prerequisites
- Python 3.8+
- pip
- A free OpenRouteService API key → [Sign up here](https://openrouteservice.org/dev/#/signup)

---

### 1. Clone the Repository

```bash
git clone <your-repo-url>
cd fuel_route_api
```

### 2. Create & Activate Virtual Environment

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Mac/Linux
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Add Your API Key

Open `core/settings.py` and add your OpenRouteService API key:

```python
ORS_API_KEY = 'your_openrouteservice_api_key_here'
```

### 5. Run Migrations

```bash
python manage.py makemigrations
python manage.py migrate
```

### 6. Load Fuel Station Data

Make sure `fuel-prices-assessment.csv` is in the root directory (same folder as `manage.py`), then run:

```bash
python manage.py load_stations
```

Expected output:
```
Done! 6738 stations loaded, 1413 duplicates skipped.
```

### 7. Start the Server

```bash
python manage.py runserver
```

Server runs at `http://127.0.0.1:8000/`

---

## API Endpoints

### `POST /api/route/` — Plan a Route

Takes a start and end US location and returns optimal fuel stops with total cost.

**Request Body:**
```json
{
    "start": "New York, NY",
    "end": "Los Angeles, CA"
}
```

**Response:**
```json
{
    "start": "New York, New York, United States",
    "end": "Los Angeles, California, United States",
    "total_distance_miles": 2789.5,
    "total_gallons_needed": 278.95,
    "total_fuel_cost_usd": 895.20,
    "states_along_route": ["NY", "PA", "OH", "IN", "IL", "MO", "OK", "TX", "NM", "AZ", "CA"],
    "fuel_stops": [
        {
            "stop_number": 1,
            "station_name": "SHENANDOAH TRUCK CENTER",
            "address": "1234 Highway 81",
            "city": "Shenandoah",
            "state": "PA",
            "retail_price": 2.899,
            "miles_from_start": 400,
            "gallons_filled": 40.0,
            "cost_at_this_stop": 115.96
        }
    ],
    "route_geometry": { "...GeoJSON route data..." }
}
```

**Error Responses:**

| Status | Meaning |
|---|---|
| 400 | Missing start/end or location not found |
| 502 | OpenRouteService API call failed |

---

### `GET /api/stations/` — List Fuel Stations

Returns the 50 cheapest fuel stations in the database.

```
GET /api/stations/
GET /api/stations/?state=TX
```

**Response:**
```json
[
    {
        "id": 1,
        "name": "SHENANDOAH TRUCK CENTER",
        "address": "Route 11",
        "city": "Shenandoah",
        "state": "VA",
        "retail_price": 2.899
    }
]
```

---

## How It Works

```
POST /api/route/ { start, end }
        │
        ├── 1. Nominatim geocode "start" → lat/lng         (1 API call)
        ├── 2. Nominatim geocode "end"   → lat/lng         (1 API call)
        │
        ├── 3. OpenRouteService → full route GeoJSON        (1 API call)
        │         └── extracts total distance in meters
        │
        ├── 4. Sample 10 waypoints along route
        │         └── Nominatim reverse geocode → state     (~10 lightweight calls)
        │         └── builds ordered list of US states crossed
        │
        ├── 5. Every 400 miles → find cheapest station      (pure DB query)
        │         └── FuelStation.objects.filter(state=X)
        │                        .order_by('retail_price')
        │                        .first()
        │
        └── 6. Calculate cost per leg + remaining miles
                  └── (miles / 10 mpg) × price = cost
```

### Fuel Stop Logic

- Vehicle range: **500 miles**
- Stop interval: **400 miles** (100 mile safety buffer)
- Number of stops: `int(total_miles / 400)`
- Cost per stop: `40 gallons × station price`
- Final leg: `remaining_miles / 10 × avg_price`

---

## Design Decisions

### Why state-based station matching instead of geocoding all stations?

The CSV has 8000+ stations with **no lat/lng coordinates**. Geocoding each one via Nominatim at 1 request/second would take **over 2 hours**. Instead, we detect which US states the route passes through and find the cheapest station in each state — a pure database query that takes milliseconds.

### Why 400 miles between stops?

The vehicle has a 500 mile range. Stopping every 400 miles provides a **100 mile safety buffer** accounting for detours, traffic, or the station being slightly off route.

### Why Nominatim instead of Google Maps Geocoding?

Nominatim is **completely free** with no API key and no billing. For this use case it's accurate enough and keeps the project free from paid services.

### Why SQLite instead of PostgreSQL?

SQLite is zero-configuration and built into Python. For this assessment with 8000 records and single-user access, it performs excellently. PostgreSQL would be the choice for production with concurrent users.

### API Call Efficiency

| Call | Service | Count |
|---|---|---|
| Geocode start | Nominatim | 1 |
| Geocode end | Nominatim | 1 |
| Get route | OpenRouteService | 1 |
| State detection | Nominatim reverse | ~10 lightweight |
| Fuel station lookup | SQLite (no API) | 0 |
| **Total external** | | **~12 max** |

---

## Requirements File

```
django==4.2.29
djangorestframework==3.15.0
requests==2.31.0
pandas==2.0.3
```

Install with:
```bash
pip install -r requirements.txt
```

---

## Future Improvements

- **Redis caching** — Cache repeated routes to avoid redundant API calls
- **JWT Authentication** — Secure endpoints with token-based auth
- **Station geocoding** — Background Celery task to geocode all stations once for precise geographic matching
- **PostgreSQL + PostGIS** — Geographic distance queries for more accurate nearby station finding
- **Swagger docs** — Auto-generated API documentation with `drf-spectacular`
- **Docker** — Containerize for easy deployment
- **Rate limiting** — Prevent API abuse with `django-ratelimit`
- **Fuel type filtering** — Diesel vs regular gasoline options

---

## Author

Built as a backend engineering assessment project demonstrating Django REST API development, third-party API integration, and geospatial route optimization.
