
from rest_framework import serializers
from .models import FuelStation


class FuelStationSerializer(serializers.ModelSerializer):
    class Meta:
        model = FuelStation
        fields = '__all__'


class FuelStopSerializer(serializers.Serializer):
    """Represents a single recommended fuel stop along the route"""
    stop_number = serializers.IntegerField()
    station_name = serializers.CharField()
    address = serializers.CharField()
    city = serializers.CharField()
    state = serializers.CharField()
    retail_price = serializers.FloatField()
    miles_from_start = serializers.FloatField()
    gallons_filled = serializers.FloatField()
    cost_at_this_stop = serializers.FloatField()


class RouteResponseSerializer(serializers.Serializer):
    """The full API response for a route request"""
    start = serializers.CharField()
    end = serializers.CharField()
    total_distance_miles = serializers.FloatField()
    total_gallons_needed = serializers.FloatField()
    total_fuel_cost_usd = serializers.FloatField()
    states_along_route = serializers.ListField(child=serializers.CharField())
    fuel_stops = FuelStopSerializer(many=True)
    route_geometry = serializers.DictField()