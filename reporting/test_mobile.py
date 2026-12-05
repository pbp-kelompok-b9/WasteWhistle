import base64
from io import BytesIO
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.urls import reverse
from PIL import Image
from rest_framework.test import APITestCase

from rewards.services import hitung_poin
from .models import Report, ReportPhoto


def image_data(color):
    buffer = BytesIO()
    Image.new("RGB", (16, 12), color).save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


class ReportingMobileTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="pelapor", password="test-password")
        self.client.force_authenticate(self.user)
        self.url = reverse("report-list")
        self.payload = dict(title="Sampah di halte", description="Botol plastik", latitude="-6.200000",
                            longitude="106.800000", photo=image_data("green"), submission_id=str(uuid4()))

    def create(self):
        result = self.client.post(self.url, self.payload, format="json")
        self.assertEqual(result.status_code, 201, result.data)
        return result.data["id"]

    def test_photo_retry_conflict_and_points(self):
        pk = self.create()
        again = self.client.post(self.url, self.payload, format="json")
        self.assertEqual((again.status_code, again.data["id"], again.data["has_photo"]), (200, pk, True))
        conflict = self.client.post(self.url, {**self.payload, "photo": image_data("red")}, format="json")
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(hitung_poin(self.user), 10)
        self.assertEqual(ReportPhoto.objects.count(), 1)

    def test_invalid_photo_rolls_back_report_and_points(self):
        response = self.client.post(self.url, {**self.payload, "photo": "dGVzdA=="}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("photo", response.data)
        self.assertEqual(Report.objects.count(), 0)
        self.assertEqual(hitung_poin(self.user), 0)

    def test_web_records_and_photo_lifecycle(self):
        self.payload.pop("photo")
        pk = self.create()
        detail = reverse("report-detail", args=[pk])
        photo = reverse("report-photo", args=[pk])
        self.assertFalse(self.client.get(detail).data["has_photo"])
        self.assertEqual(self.client.get(photo).status_code, 404)
        self.assertTrue(self.client.patch(detail, {"photo": image_data("blue")}, format="json").data["has_photo"])
        self.assertTrue(self.client.patch(detail, {"title": "Baru"}, format="json").data["has_photo"])
        response = self.client.get(photo)
        self.assertEqual(response["Content-Type"], "image/jpeg")
        self.assertEqual(Image.open(BytesIO(response.content)).size, (16, 12))
        self.assertFalse(self.client.patch(detail, {"photo": None}, format="json").data["has_photo"])
        self.client.patch(detail, {"photo": image_data("red")}, format="json")
        self.assertEqual(self.client.delete(detail).status_code, 204)
        self.assertFalse(ReportPhoto.objects.exists())

    def test_ownership_and_staff_actions(self):
        pk = self.create()
        other = get_user_model().objects.create_user(username="tetangga")
        self.client.force_authenticate(other)
        self.assertFalse(self.client.get(reverse("report-map")).data[0]["is_mine"])
        photo = reverse("report-photo", args=[pk])
        self.assertEqual(self.client.get(photo).status_code, 404)
        other.is_staff = True
        other.save()
        self.assertEqual(self.client.get(photo).status_code, 200)
        self.assertEqual(self.client.patch(reverse("report-detail", args=[pk]), {"title": "x"}).status_code, 404)
        self.assertEqual(self.client.post(reverse("report-resolve", args=[pk])).status_code, 200)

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
