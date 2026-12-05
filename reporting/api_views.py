from uuid import uuid4

from django.db import transaction
from rest_framework import status, viewsets
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from .models import Report
from .serializers import CreateReportSerializer, ReportSerializer


class LoginThrottle(AnonRateThrottle):
    rate = "30/minute"


class ReportLogin(ObtainAuthToken):
    throttle_classes = [LoginThrottle]

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        token, _ = Token.objects.get_or_create(user=user)
        response = Response({"token": token.key, "can_moderate": user.is_staff or user.is_superuser})
        response["Cache-Control"] = "no-store"
        return response


class ReportViewSet(viewsets.ModelViewSet):
    serializer_class = ReportSerializer
    authentication_classes = (TokenAuthentication, SessionAuthentication)
    permission_classes = (IsAuthenticated,)

    def get_queryset(self):
        reports = Report.objects.all()
        if self.action in {"update", "partial_update", "resolve"}:
            reports = reports.select_for_update()
        user = self.request.user
        if self.action == "map" or (
            self.action in {"resolve", "destroy"} and (user.is_staff or user.is_superuser)
        ):
            return reports
        return reports.filter(reporter=user)

    def get_serializer_class(self):
        return CreateReportSerializer if self.action == "create" else ReportSerializer

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        key = data.pop("submission_id", None) or uuid4()
        data.setdefault("location_note", "")
        report, created = Report.objects.get_or_create(
            submission_id=key, defaults={"reporter": request.user, **data},
        )
        if not created and (
            report.reporter_id != request.user.pk
            or any(getattr(report, name) != value for name, value in data.items())
        ):
            return Response({"detail": "ID pengiriman sudah digunakan."}, status=status.HTTP_409_CONFLICT)
        return Response(ReportSerializer(report).data,
                        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        # Lock the row so a concurrent edit cannot overwrite a resolution.
        return super().update(request, *args, **kwargs)

    @action(detail=False, methods=["get"])
    def map(self, request):
        return self.list(request)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def resolve(self, request, pk=None):
        report = self.get_object()
        report.is_resolved = True
        report.save(update_fields=["is_resolved"])
        return Response({"id": report.pk, "is_resolved": True})
