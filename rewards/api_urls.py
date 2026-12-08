from django.urls import path
from rest_framework.routers import SimpleRouter

from . import api_views
from .api_views import RewardViewSet

router = SimpleRouter()
router.register("rewards", RewardViewSet, basename="reward")

urlpatterns = [
    path(
        "image-proxy/",
        api_views.proxy_reward_image,
        name="reward_image_proxy",
    ),
] + router.urls
