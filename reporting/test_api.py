from uuid import uuid4

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from rewards.services import hitung_poin
from .models import Report


class ReportingAPITests(APITestCase):
    def setUp(self):
        users = get_user_model().objects
        self.owner = users.create_user(username="pelapor")
        self.other = users.create_user(username="warga")
        self.staff = users.create_user(username="petugas", is_staff=True)
        self.url = reverse("report-list")
        self.data = {
            "title": "Sampah di halte", "latitude": "-6.362000",
            "longitude": "106.827000", "description": "Dua kantong plastik",
            "submission_id": str(uuid4()),
        }

    def login_as(self, user):
        token, _ = Token.objects.get_or_create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def test_login_validation_and_retry(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.login_as(self.owner)
        invalid = self.client.post(self.url, {**self.data, "latitude": "91"}, format="json")
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("latitude", invalid.data)
        data = {**self.data, "reporter": self.other.pk, "is_resolved": True}
        first = self.client.post(self.url, data, format="json")
        self.assertEqual(first.status_code, 201)
        self.assertFalse(first.data["is_resolved"])
        replay = self.client.post(self.url, data, format="json")
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay.data["id"], first.data["id"])
        conflict = self.client.post(self.url, {**data, "title": "Judul lain"}, format="json")
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(hitung_poin(self.owner), 10)
        self.assertEqual(Report.objects.get().reporter, self.owner)

    def test_web_report_visibility_edit_resolve_and_delete(self):
        report = Report.objects.create(reporter=self.owner, **self.data)
        detail = reverse("report-detail", args=[report.pk])
        resolve = reverse("report-resolve", args=[report.pk])
        self.login_as(self.other)
        self.assertEqual(self.client.get(self.url).data, [])
        self.assertEqual(self.client.get(reverse("report-map")).data[0]["id"], report.pk)
        for response in (
            self.client.get(detail), self.client.patch(detail, {"title": "X"}),
            self.client.post(resolve), self.client.delete(detail),
        ):
            self.assertEqual(response.status_code, 404)
        self.login_as(self.owner)
        self.assertEqual(self.client.get(detail).status_code, 200)
        self.assertEqual(self.client.patch(detail, {"title": "Judul baru"}).status_code, 200)
        self.login_as(self.staff)
        self.assertTrue(self.client.post(resolve).data["is_resolved"])
        report.refresh_from_db()
        self.assertTrue(report.is_resolved)
        self.assertEqual(report.title, "Judul baru")
        self.assertEqual(self.client.delete(detail).status_code, 204)
