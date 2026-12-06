from rest_framework import serializers

from .models import Report


class ReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = Report
        fields = (
            "id", "title", "description", "latitude", "longitude",
            "location_note", "created_at", "is_resolved",
        )
        read_only_fields = ("id", "created_at", "is_resolved")


class CreateReportSerializer(ReportSerializer):
    submission_id = serializers.UUIDField(write_only=True, required=False)

    class Meta(ReportSerializer.Meta):
        fields = (*ReportSerializer.Meta.fields, "submission_id")
