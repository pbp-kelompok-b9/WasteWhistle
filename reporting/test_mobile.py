from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase


class ReportingMobileTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="pelapor", password="test-password")
        self.url = reverse("report-list")

    def test_token_login_and_list(self):
        self.client.force_authenticate(user=None)
        url = reverse("report-login")
        bad = self.client.post(url, {"username": "pelapor", "password": "wrong"}, format="json")
        self.assertEqual(bad.status_code, 400)
        good = self.client.post(url, {"username": "pelapor", "password": "test-password"}, format="json")
        self.assertEqual(good.status_code, 200)
        self.assertFalse(good.data["can_moderate"])
        self.client.credentials(HTTP_AUTHORIZATION="Token " + good.data["token"])
        self.assertEqual(self.client.get(self.url).status_code, 200)
