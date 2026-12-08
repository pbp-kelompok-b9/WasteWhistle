from django.urls import path
from directory import api_views
from rest_framework.authtoken import views as authtoken_views

app_name = "api"
urlpatterns = [
    path("wastebanks/", api_views.wastebank_list, name="wastebank-list"),
    path("wastebanks/<uuid:wastebank_id>/", api_views.wastebank_detail, name="wastebank-detail"),
    path("auth/token/", authtoken_views.obtain_auth_token, name="api_token_auth"),
    path("auth/logout/", api_views.api_logout, name="api_logout"),
]