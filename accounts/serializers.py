from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from .services import onboard_business


User = get_user_model()
LEGAL_VERSION = "2026-09-24"


class SalespersonSerializer(serializers.ModelSerializer):
    branch_name = serializers.CharField(source="branch.name", read_only=True)
    permissions = serializers.SerializerMethodField()

    def get_permissions(self, obj):
        profile = getattr(obj, "access_profile", None)
        return profile.permissions if profile else {}

    class Meta:
        model = User
        fields = [
            "id",
            "first_name",
            "last_name",
            "username",
            "role",
            "commission_rate",
            "phone",
            "branch",
            "branch_name",
            "is_active",
            "can_apply_discount",
            "max_discount_percentage",
            "permissions",
            "last_login",
            "created_at",
        ]
        read_only_fields = fields


class RegisterSerializer(serializers.Serializer):

    accept_terms = serializers.BooleanField(write_only=True)

    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=True
    )

    phone = serializers.CharField(max_length=20)

    password = serializers.CharField(
        write_only=True,
        min_length=8
    )

    business_name = serializers.CharField(max_length=200)

    town = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True
    )

    county = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True
    )

    def validate_phone(self, value):
        if User.objects.filter(phone=value).exists():
            raise serializers.ValidationError(
                "A user with this phone number already exists."
            )

        return value

    def validate_accept_terms(self, value):
        if value is not True:
            raise serializers.ValidationError(
                "You must accept the Terms of Service and Privacy Policy."
            )
        return value

    @transaction.atomic
    def create(self, validated_data):

        validated_data.pop("accept_terms")

        first_name = validated_data.pop("first_name")
        last_name = validated_data.pop("last_name", "")
        phone = validated_data.pop("phone")
        password = validated_data.pop("password")

        business_name = validated_data.pop("business_name")
        town = validated_data.pop("town", "")
        county = validated_data.pop("county", "")

        result = onboard_business(
            business_name=business_name,
            owner_first_name=first_name,
            owner_last_name=last_name,
            phone=phone,
            password=password,
            branch_name="Main Shop",
        )
        business = result["business"]
        business.town = town
        business.county = county
        business.save(update_fields=["town", "county"])
        branch = result["branch"]
        branch.town = town
        branch.is_main = True
        branch.save(update_fields=["town", "is_main"])
        owner = result["owner"]
        owner.terms_accepted_at = timezone.now()
        owner.terms_version = LEGAL_VERSION
        owner.privacy_version = LEGAL_VERSION
        owner.save(update_fields=[
            "terms_accepted_at",
            "terms_version",
            "privacy_version",
        ])
        return owner
