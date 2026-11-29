from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import UserSession
from accounts.services import onboard_business
from .models import PlatformAuditLog, TenantAccount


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
