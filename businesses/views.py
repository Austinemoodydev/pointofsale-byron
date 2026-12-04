from django.db import transaction

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import (
    BusinessSerializer,
    BusinessSettingsSerializer,
    BranchOnboardingSerializer,
    CashPOSSettingsSerializer,
    ReceiptSettingsSerializer,
    TaxSettingsSerializer,
)
from .services import provision_business_settings


class BusinessConfigurationAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def _instances(self, request):
        business = request.user.business
        if business is None:
            return None
        return {"business": business, **provision_business_settings(business=business)}

    def _response(self, instances):
        return Response({
            "business": BusinessSerializer(instances["business"]).data,
            "business_settings": BusinessSettingsSerializer(
                instances["business_settings"]
            ).data,
            "receipt_settings": ReceiptSettingsSerializer(
                instances["receipt_settings"]
            ).data,
            "tax_settings": TaxSettingsSerializer(instances["tax_settings"]).data,
            "cash_pos_settings": CashPOSSettingsSerializer(
                instances["cash_pos_settings"]
            ).data,
            "branch": BranchOnboardingSerializer(
                self.request.user.branch
            ).data if self.request.user.branch_id else None,
            "owner": {
                "first_name": self.request.user.first_name,
                "last_name": self.request.user.last_name,
                "phone": self.request.user.phone,
            },
        })

    def get(self, request):
        instances = self._instances(request)
        if instances is None:
            return Response(
                {"detail": "Business not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return self._response(instances)

    @transaction.atomic
    def patch(self, request):
        if request.user.role not in ["owner", "admin", "manager"]:
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )

        requested_settings = request.data.get("business_settings", {})

        # Completing/reopening onboarding is an owner/admin action.
        if (
            "onboarding_completed" in requested_settings
            and request.user.role not in ["owner", "admin"]
        ):
            return Response(
                {"detail": "Only the owner or administrator can change onboarding completion."},
                status=status.HTTP_403_FORBIDDEN,
            )

        instances = self._instances(request)
        if instances is None:
            return Response(
                {"detail": "Business not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if requested_settings.get("onboarding_completed") is True:
            from inventory.models import Warehouse
            from sales.models import PaymentMethod

            missing = []
            business_id = request.user.business_id
            if not Warehouse.objects.filter(business_id=business_id, is_active=True).exists():
                missing.append("an active warehouse")
            if PaymentMethod.objects.filter(business_id=business_id, is_active=True).count() < 6:
                missing.append("the six default payment methods")
            if missing:
                return Response(
                    {"detail": "Complete required setup first: " + ", ".join(missing) + "."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        serializers = [
            BusinessSerializer(
                instances["business"],
                data=request.data.get("business", {}),
                partial=True,
            ),
            BusinessSettingsSerializer(
                instances["business_settings"],
                data=request.data.get("business_settings", {}),
                partial=True,
            ),
            ReceiptSettingsSerializer(
                instances["receipt_settings"],
                data=request.data.get("receipt_settings", {}),
                partial=True,
            ),
            TaxSettingsSerializer(
                instances["tax_settings"],
                data=request.data.get("tax_settings", {}),
                partial=True,
            ),
            CashPOSSettingsSerializer(
                instances["cash_pos_settings"],
                data=request.data.get("cash_pos_settings", {}),
                partial=True,
            ),
        ]
        if request.user.branch_id and "branch" in request.data:
            serializers.append(
                BranchOnboardingSerializer(
                    request.user.branch,
                    data=request.data["branch"],
                    partial=True,
                )
            )
        for serializer in serializers:
            serializer.is_valid(raise_exception=True)
        for serializer in serializers:
            serializer.save()
        if requested_settings.get("onboarding_completed") is True:
            from controlplane.services import start_tenant_trial

            start_tenant_trial(business=instances["business"])
        owner_data = request.data.get("owner", {})
        if owner_data:
            request.user.first_name = owner_data.get(
                "first_name", request.user.first_name
            ).strip()
            request.user.last_name = owner_data.get(
                "last_name", request.user.last_name
            ).strip()
            request.user.save(update_fields=["first_name", "last_name"])
        return self._response(instances)


class BusinessBranchListAPIView(APIView):
    """
    Return active branches belonging only to the authenticated user's business.

    Used by onboarding/staff setup so users never have to type database IDs.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not request.user.business_id:
            return Response(
                {"detail": "Business not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        from .models import Branch

        branches = Branch.objects.filter(
            business_id=request.user.business_id,
            is_active=True,
        ).order_by("-is_main", "name")

        return Response(
            BranchOnboardingSerializer(
                branches,
                many=True,
            ).data
        )
