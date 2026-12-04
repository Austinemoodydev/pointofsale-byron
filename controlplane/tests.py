from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from datetime import timedelta
from unittest.mock import patch

from accounts.models import UserSession
from accounts.services import onboard_business
from .models import PlatformAuditLog, TenantAccount, TenantPayment
from .services import start_tenant_trial


class PlatformControlPlaneTests(TestCase):
    def setUp(self):
        self.tenant = onboard_business(
            business_name="Managed Retailer", owner_first_name="Tenant", owner_last_name="Owner",
            phone="0700999001", password="TestPass123",
        )
        self.admin = get_user_model().objects.create_superuser(
            username="platform-admin", password="AdminPass123", email="ops@dukaos.test",
        )
        self.client = APIClient()

    def test_tenant_user_cannot_access_platform(self):
        self.client.force_authenticate(self.tenant["owner"])
        self.assertEqual(self.client.get("/api/v1/platform/dashboard/").status_code, 403)

    def test_admin_can_view_dashboard_and_tenant_scoped_users(self):
        self.client.force_authenticate(self.admin)
        dashboard = self.client.get("/api/v1/platform/dashboard/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(dashboard.data["businesses"], 1)
        users = self.client.get(
            "/api/v1/platform/users/", {"business_id": self.tenant["business"].id},
        )
        self.assertEqual(users.status_code, 200)
        self.assertEqual(len(users.data), 1)

    def test_admin_can_create_trial_business_and_owner(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post("/api/v1/platform/tenants/", {
            "business_name": "New Client Shop",
            "owner_first_name": "Byron",
            "owner_last_name": "Felix",
            "phone": "0700888123",
            "email": "byron@example.test",
            "town": "Migori",
            "plan_name": "Starter",
            "temporary_password": "InitialPass123",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["name"], "New Client Shop")
        self.assertEqual(response.data["status"], "trial")
        self.assertIsNone(response.data["trial_ends_at"])
        owner = get_user_model().objects.get(phone="0700888123")
        self.assertEqual(owner.business_id, response.data["id"])
        self.assertTrue(owner.check_password("InitialPass123"))
        self.assertTrue(PlatformAuditLog.objects.filter(action="tenant_created", business_id=response.data["id"]).exists())

    def test_suspend_revokes_sessions_and_is_audited(self):
        UserSession.objects.create(user=self.tenant["owner"], session_id="tenant-session")
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            f"/api/v1/platform/tenants/{self.tenant['business'].id}/status/",
            {"action": "suspend", "reason": "Security investigation"}, format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.tenant["business"].refresh_from_db()
        self.assertFalse(self.tenant["business"].is_active)
        self.assertIsNotNone(UserSession.objects.get(session_id="tenant-session").revoked_at)
        log = PlatformAuditLog.objects.get(action="tenant_suspend")
        self.assertEqual(log.reason, "Security investigation")
        with self.assertRaises(ValidationError):
            log.delete()

    def test_deactivate_user_requires_reason(self):
        self.client.force_authenticate(self.admin)
        url = f"/api/v1/platform/users/{self.tenant['owner'].id}/action/"
        self.assertEqual(self.client.post(url, {"action": "deactivate"}, format="json").status_code, 400)
        response = self.client.post(url, {"action": "deactivate", "reason": "Owner request"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.tenant["owner"].refresh_from_db()
        self.assertFalse(self.tenant["owner"].is_active)
        self.assertTrue(PlatformAuditLog.objects.filter(action="user_deactivate").exists())

    def test_trial_starts_once_when_business_setup_is_completed(self):
        account = start_tenant_trial(business=self.tenant["business"])
        first_start = account.trial_started_at
        self.assertIsNotNone(first_start)
        self.assertEqual(account.trial_ends_at - first_start, timedelta(days=14))
        self.assertEqual(account.grace_ends_at - account.trial_ends_at, timedelta(days=7))

        later = start_tenant_trial(business=self.tenant["business"])
        self.assertEqual(later.trial_started_at, first_start)

    def test_past_due_business_becomes_read_only_after_grace(self):
        account = TenantAccount.objects.create(
            business=self.tenant["business"],
            status="past_due",
            grace_ends_at=timezone.now() - timedelta(seconds=1),
        )
        token = RefreshToken.for_user(self.tenant["owner"]).access_token
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        response = self.client.post("/api/v1/pos-sales/create/", {}, format="json")

        self.assertEqual(response.status_code, 403)
        account.refresh_from_db()
        self.assertEqual(account.status, "past_due")

    def test_existing_past_due_account_without_grace_gets_seven_days(self):
        account = TenantAccount.objects.create(
            business=self.tenant["business"],
            status="past_due",
        )
        token = RefreshToken.for_user(self.tenant["owner"]).access_token
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        response = self.client.post("/api/v1/pos-sales/create/", {}, format="json")

        self.assertEqual(response.status_code, 400)
        account.refresh_from_db()
        self.assertGreater(account.grace_ends_at, timezone.now())

    @patch("controlplane.views.initiate_platform_stk")
    def test_owner_can_request_activation_stk_for_one_branch(self, initiate_stk):
        initiate_stk.return_value = {
            "ResponseCode": "0",
            "CheckoutRequestID": "ws_CO_test_activation",
            "MerchantRequestID": "merchant_activation",
            "CustomerMessage": "STK sent",
        }
        account = TenantAccount.objects.create(business=self.tenant["business"])
        self.client.force_authenticate(self.tenant["owner"])

        response = self.client.post(
            "/api/v1/billing/stk/",
            {"purpose": "activation", "phone_number": "0712345678"},
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["amount"], "33000.00")
        payment = account.payments.get()
        self.assertEqual(payment.phone_number, "254712345678")
        self.assertEqual(payment.checkout_request_id, "ws_CO_test_activation")

    @override_settings(PLATFORM_MPESA_CALLBACK_TOKEN="callback-secret")
    def test_successful_activation_callback_enables_monthly_service(self):
        account = TenantAccount.objects.create(business=self.tenant["business"], status="trial")
        payment = TenantPayment.objects.create(
            account=account,
            purpose="activation",
            amount="33000.00",
            phone_number="254712345678",
            checkout_request_id="ws_CO_activation_callback",
        )

        response = self.client.post(
            "/api/v1/billing/mpesa/callback/callback-secret/",
            {
                "Body": {
                    "stkCallback": {
                        "CheckoutRequestID": payment.checkout_request_id,
                        "ResultCode": 0,
                        "ResultDesc": "Success",
                        "CallbackMetadata": {
                            "Item": [
                                {"Name": "Amount", "Value": 33000},
                                {"Name": "MpesaReceiptNumber", "Value": "QWE1234567"},
                            ],
                        },
                    },
                },
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        account.refresh_from_db()
        payment.refresh_from_db()
        self.assertEqual(payment.status, "completed")
        self.assertEqual(payment.mpesa_receipt, "QWE1234567")
        self.assertEqual(account.status, "active")
        self.assertIsNotNone(account.setup_fee_paid_at)
        self.assertGreater(account.subscription_ends_at, timezone.now())
