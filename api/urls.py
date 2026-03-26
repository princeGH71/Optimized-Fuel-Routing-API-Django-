from django.urls import path
from .views import RoutePlanView, FuelStationListView
 
urlpatterns = [
    path('route/', RoutePlanView.as_view(), name='route-plan'),
    path('stations/', FuelStationListView.as_view(), name='station-list'),
]