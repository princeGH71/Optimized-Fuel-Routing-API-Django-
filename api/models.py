from django.db import models

class FuelStation(models.Model):
    opis_id = models.IntegerField(unique=True)
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=255)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=2)
    retail_price = models.FloatField()
    latitude = models.FloatField(null=True, blank=True)   # we'll populate later
    longitude = models.FloatField(null=True, blank=True)  # we'll populate later

    def __str__(self):
        return f"{self.name} - {self.city}, {self.state} (${self.retail_price})"