from django.utils.html import strip_tags
from rest_framework import serializers
from .models import Comment


class CommentSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    is_staff = serializers.BooleanField(source="user.is_staff", read_only=True)
    is_superuser = serializers.BooleanField(source="user.is_superuser", read_only=True)
    is_edited = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = [
            "id",
            "username",
            "is_staff",
            "is_superuser",
            "content",
            "created_at",
            "is_edited",
        ]
        read_only_fields = [
            "id",
            "username",
            "is_staff",
            "is_superuser",
            "created_at",
            "is_edited",
        ]

    def validate_content(self, value):
        value = strip_tags(value).strip()
        if not value:
            raise serializers.ValidationError("Content cannot be empty.")
        return value

    def get_is_edited(self, obj):
        if hasattr(obj, "is_edited"):
            return bool(obj.is_edited)
        if getattr(obj, "updated_at", None) and getattr(obj, "created_at", None):
            return (obj.updated_at - obj.created_at).total_seconds() > 1
        return False
