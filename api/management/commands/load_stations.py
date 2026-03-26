
import pandas as pd
from django.core.management.base import BaseCommand
from api.models import FuelStation

class Command(BaseCommand):
    help = 'Load fuel stations from CSV file'

    def handle(self, *args, **kwargs):
        # df = pd.read_csv('fuel-prices-assessment.csv')
        df = pd.read_csv('A:\\Django_API\\fuel-prices-assessment.csv')

        created_count = 0
        skipped_count = 0

        for _, row in df.iterrows():
            _, created = FuelStation.objects.get_or_create(
                opis_id=row['OPIS Truckstop ID'],
                defaults={
                    'name': row['Truckstop Name'],
                    'address': row['Address'],
                    'city': row['City'],
                    'state': row['State'],
                    'retail_price': row['Retail Price'],
                }
            )
            if created:
                created_count += 1
            else:
                skipped_count += 1

        self.stdout.write(self.style.SUCCESS(
            f'Done! {created_count} stations loaded, {skipped_count} duplicates skipped.'
        ))