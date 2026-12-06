from django.urls import path
from . import api_views
from rest_framework.authtoken import views as authtoken_views

app_name = "comment_api"



urlpatterns = [
    path("comments/", api_views.comment_list, name="comment-list"),
    path("comments/<int:pk>/", api_views.comment_detail, name="comment-detail"),
    path("auth/token/", authtoken_views.obtain_auth_token, name="api_token_auth"),
    path("auth/logout/", api_views.api_logout, name="api_logout"),
]
