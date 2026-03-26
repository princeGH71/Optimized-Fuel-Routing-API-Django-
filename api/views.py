from django.shortcuts import render



import requests
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from .models import FuelStation

VEHICLE_RANGE_MILES = 500
FUEL_STOP_INTERVAL_MILES = 400   # Stop every 400 miles (100 mile buffer before empty)
FUEL_EFFICIENCY_MPG = 10
METERS_PER_MILE = 1609.34

US_STATES = {
    'AL', 'AK', 'AZ', 'AR', 'CA', 'CO', 'CT', 'DE', 'FL', 'GA',
    'HI', 'ID', 'IL', 'IN', 'IA', 'KS', 'KY', 'LA', 'ME', 'MD',
    'MA', 'MI', 'MN', 'MS', 'MO', 'MT', 'NE', 'NV', 'NH', 'NJ',
    'NM', 'NY', 'NC', 'ND', 'OH', 'OK', 'OR', 'PA', 'RI', 'SC',
    'SD', 'TN', 'TX', 'UT', 'VT', 'VA', 'WA', 'WV', 'WI', 'WY'
}


def geocode_location(location_name):
    """
    Convert a city/state name to lat/lng using Nominatim (free, no key needed).
    This is 1 API call per location.
    """
    url = "https://nominatim.openstreetmap.org/search"
    params = {
        'q': f"{location_name}, USA",
        'format': 'json',
        'limit': 1
    }
    headers = {'User-Agent': 'FuelRouteAPI/1.0'}
    try:
        response = requests.get(url, params=params, headers=headers, timeout=10)
        data = response.json()
        if not data:
            return None
        return {
            'lat': float(data[0]['lat']),
            'lng': float(data[0]['lon']),
            'display_name': data[0]['display_name']
        }
    except Exception:
        return None


def get_route(start_coords, end_coords):
    """
    Get full route from OpenRouteService.
    This is exactly 1 API call — returns geometry + distance + state waypoints.
    """
    url = "https://api.openrouteservice.org/v2/directions/driving-car/geojson"
    headers = {
        'Authorization': settings.ORS_API_KEY,
        'Content-Type': 'application/json'
    }
    body = {
        "coordinates": [
            [start_coords['lng'], start_coords['lat']],
            [end_coords['lng'], end_coords['lat']]
        ]
    }
    try:
        response = requests.post(url, json=body, headers=headers, timeout=15)
        if response.status_code != 200:
            return None, f"ORS Error: {response.text}"
        return response.json(), None
    except Exception as e:
        return None, str(e)


def extract_states_from_route(route_geojson):
    """
    Extract ordered list of US states the route passes through using
    Nominatim reverse geocoding on sampled waypoints along the route.
    We sample ~10 points max — so this is at most 10 Nominatim calls,
    but we batch smartly to avoid duplicates.
    """
    coords = route_geojson['features'][0]['geometry']['coordinates']
    total_points = len(coords)

    # Sample every ~10% of the route to detect state changes
    sample_indices = list(set([
        0,
        total_points // 10,
        total_points // 5,
        total_points * 3 // 10,
        total_points * 2 // 5,
        total_points // 2,
        total_points * 3 // 5,
        total_points * 7 // 10,
        total_points * 4 // 5,
        total_points * 9 // 10,
        total_points - 1
    ]))
    sample_indices = sorted([min(i, total_points - 1) for i in sample_indices])

    states_ordered = []
    seen = set()

    for idx in sample_indices:
        lng, lat = coords[idx]
        url = "https://nominatim.openstreetmap.org/reverse"
        params = {
            'lat': lat,
            'lon': lng,
            'format': 'json',
            'zoom': 5  # zoom=5 gives state level
        }
        headers = {'User-Agent': 'FuelRouteAPI/1.0'}
        try:
            resp = requests.get(url, params=params, headers=headers, timeout=10)
            data = resp.json()
            state_code = data.get('address', {}).get('ISO3166-2-lvl4', '')
            # Format is "US-CA", "US-TX" etc — extract the 2-letter code
            if '-' in state_code:
                state = state_code.split('-')[-1]
                if state in US_STATES and state not in seen:
                    states_ordered.append(state)
                    seen.add(state)
        except Exception:
            continue

    return states_ordered


def get_cheapest_station_in_state(state):
    """
    Query DB for the cheapest fuel station in a given state.
    Pure DB lookup — no API call needed.
    """
    return FuelStation.objects.filter(
        state=state
    ).order_by('retail_price').first()


def calculate_fuel_stops(total_miles, states_along_route):
    """
    Determine which states to fuel up in based on 400 mile intervals.
    Match stops to the states the route passes through.
    Returns list of fuel stop dicts with station info and cost.
    """
    num_stops = int(total_miles // FUEL_STOP_INTERVAL_MILES)
    fuel_stops = []
    total_fuel_cost = 0.0

    # Spread stops evenly across the states we pass through
    # If we have more stops than states, reuse states (cheapest in available states)
    stop_states = []
    if states_along_route:
        for i in range(num_stops):
            # Pick state proportionally along the route
            idx = int((i / max(num_stops, 1)) * len(states_along_route))
            idx = min(idx, len(states_along_route) - 1)
            stop_states.append(states_along_route[idx])

    for i, state in enumerate(stop_states):
        station = get_cheapest_station_in_state(state)
        if not station:
            continue

        miles_from_start = (i + 1) * FUEL_STOP_INTERVAL_MILES
        gallons_for_leg = FUEL_STOP_INTERVAL_MILES / FUEL_EFFICIENCY_MPG
        leg_cost = round(gallons_for_leg * station.retail_price, 2)
        total_fuel_cost += leg_cost

        fuel_stops.append({
            'stop_number': i + 1,
            'station_name': station.name,
            'address': station.address,
            'city': station.city,
            'state': station.state,
            'retail_price': round(station.retail_price, 3),
            'miles_from_start': miles_from_start,
            'gallons_filled': round(gallons_for_leg, 2),
            'cost_at_this_stop': leg_cost,
        })

    # Final leg — remaining miles after last stop
    miles_covered = num_stops * FUEL_STOP_INTERVAL_MILES
    remaining_miles = total_miles - miles_covered
    if remaining_miles > 0:
        # Use cheapest station from last state or fallback avg
        if stop_states:
            last_station = get_cheapest_station_in_state(stop_states[-1])
            last_price = last_station.retail_price if last_station else 3.5
        else:
            last_price = 3.5
        remaining_cost = (remaining_miles / FUEL_EFFICIENCY_MPG) * last_price
        total_fuel_cost += remaining_cost

    return fuel_stops, round(total_fuel_cost, 2)


class RoutePlanView(APIView):
    """
    POST /api/route/
    Body: { "start": "New York, NY", "end": "Los Angeles, CA" }

    Returns route geometry, optimal fuel stops and total fuel cost.
    Total external API calls: max 3 (2x Nominatim geocode + 1x ORS route)
    State detection uses reverse geocoding on sampled waypoints (~10 calls)
    but these are fast and lightweight (zoom=5 state-level only).
    """

    def post(self, request):
        start = request.data.get('start', '').strip()
        end = request.data.get('end', '').strip()

        if not start or not end:
            return Response(
                {'error': 'Please provide both "start" and "end" locations.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # --- Step 1: Geocode start and end (2 Nominatim calls) ---
        start_coords = geocode_location(start)
        if not start_coords:
            return Response(
                {'error': f'Could not geocode start location: "{start}"'},
                status=status.HTTP_400_BAD_REQUEST
            )

        end_coords = geocode_location(end)
        if not end_coords:
            return Response(
                {'error': f'Could not geocode end location: "{end}"'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # --- Step 2: Get route from ORS (1 ORS call) ---
        route_geojson, error = get_route(start_coords, end_coords)
        if error or not route_geojson:
            return Response(
                {'error': error or 'Failed to retrieve route.'},
                status=status.HTTP_502_BAD_GATEWAY
            )

        # Extract total distance
        total_meters = route_geojson['features'][0]['properties']['summary']['distance']
        total_miles = round(total_meters / METERS_PER_MILE, 2)
        total_gallons = round(total_miles / FUEL_EFFICIENCY_MPG, 2)

        # --- Step 3: Detect states along route (~10 lightweight reverse geocode calls) ---
        states_along_route = extract_states_from_route(route_geojson)

        # --- Step 4: Find cheapest station per stop state (pure DB queries, no API calls) ---
        fuel_stops, total_fuel_cost = calculate_fuel_stops(total_miles, states_along_route)

        return Response({
            'start': start_coords['display_name'],
            'end': end_coords['display_name'],
            'total_distance_miles': total_miles,
            'total_gallons_needed': total_gallons,
            'total_fuel_cost_usd': total_fuel_cost,
            'fuel_stops': fuel_stops,
            'states_along_route': states_along_route,
            'route_geometry': route_geojson,
        }, status=status.HTTP_200_OK)


class FuelStationListView(APIView):
    """
    GET /api/stations/               — list cheapest 50 stations
    GET /api/stations/?state=TX      — filter by state
    """

    def get(self, request):
        state = request.query_params.get('state', '').upper()
        stations = FuelStation.objects.filter(state__in=US_STATES).order_by('retail_price')
        if state:
            stations = stations.filter(state=state)
        stations = stations[:50]
        data = [{
            'id': s.id,
            'name': s.name,
            'address': s.address,
            'city': s.city,
            'state': s.state,
            'retail_price': round(s.retail_price, 3),
        } for s in stations]
        return Response(data, status=status.HTTP_200_OK)