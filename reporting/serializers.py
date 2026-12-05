from rest_framework import serializers

from .models import Report, ReportPhoto
from .photos import EvidenceField


class ReportSerializer(serializers.ModelSerializer):
    photo = EvidenceField(write_only=True, allow_null=True, required=False)
    has_photo = serializers.BooleanField(read_only=True)
    is_mine = serializers.SerializerMethodField()

    class Meta:
        model = Report
        fields = (
            "id", "title", "description", "latitude", "longitude", "location_note",
            "created_at", "is_resolved", "is_mine", "has_photo", "photo",
        )
        read_only_fields = ("id", "created_at", "is_resolved")

    def get_is_mine(self, report):
        return report.reporter_id == self.context["request"].user.pk

    def update(self, instance, validated_data):
        photo = validated_data.pop("photo", serializers.empty)
        if photo is None:
            ReportPhoto.objects.filter(report=instance).delete()
            instance.has_photo = False
        elif photo is not serializers.empty:
            ReportPhoto.objects.update_or_create(report=instance, defaults={"jpeg": photo})
            instance.has_photo = True
        return super().update(instance, validated_data)


class CreateReportSerializer(ReportSerializer):
    submission_id = serializers.UUIDField(write_only=True, required=False)

    class Meta(ReportSerializer.Meta):
        fields = (*ReportSerializer.Meta.fields, "submission_id")
