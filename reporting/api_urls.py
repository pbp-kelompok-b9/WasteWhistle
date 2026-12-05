from django.urls import path
from rest_framework.routers import SimpleRouter

from .api_views import ReportLogin, ReportViewSet

router = SimpleRouter()
router.register("reports", ReportViewSet, basename="report")
urlpatterns = [path("auth/token/", ReportLogin.as_view(), name="report-login"), *router.urls]
