import time
import requests
from django.core.management.base import BaseCommand
from api.models import FuelStation


class Command(BaseCommand):
    help = 'Geocode fuel stations to add lat/lng coordinates'

    def handle(self, *args, **kwargs):
        # Only geocode stations that don't have coordinates yet
        stations = FuelStation.objects.filter(latitude__isnull=True)
        total = stations.count()

        self.stdout.write(f'Geocoding {total} stations...')

        success = 0
        failed = 0

        for i, station in enumerate(stations):
            try:
                query = f"{station.address}, {station.city}, {station.state}, USA"
                url = "https://nominatim.openstreetmap.org/search"
                params = {
                    'q': query,
                    'format': 'json',
                    'limit': 1
                }
                headers = {'User-Agent': 'FuelRouteAPI/1.0'}
                response = requests.get(url, params=params, headers=headers)
                data = response.json()

                if data:
                    station.latitude = float(data[0]['lat'])
                    station.longitude = float(data[0]['lon'])
                    station.save()
                    success += 1
                else:
                    failed += 1

                # Progress update every 100 stations
                if (i + 1) % 100 == 0:
                    self.stdout.write(f'  Progress: {i+1}/{total} ({success} success, {failed} failed)')

                # Nominatim rate limit — max 1 request per second
                time.sleep(1)

            except Exception as e:
                self.stdout.write(f'  Error on {station.name}: {e}')
                failed += 1

        self.stdout.write(self.style.SUCCESS(
            f'Done! {success} geocoded, {failed} failed.'
        ))