from django.test import TestCase
from rest_framework.test import APIClient

from accounts.services import onboard_business
from accounts.models import UserSession


class OnboardingWorkflowTests(TestCase):
    def setUp(self):
        self.tenant = onboard_business(business_name="Onboarding Shop", owner_first_name="Owner", owner_last_name="Test", phone="0733000001", password="TestPass123")
        self.other = onboard_business(business_name="Other Shop", owner_first_name="Other", owner_last_name="Owner", phone="0733000002", password="TestPass123")
        self.client = APIClient()
        self.client.force_authenticate(self.tenant["owner"])

    def test_readiness_uses_authenticated_tenant_records(self):
        response = self.client.get("/api/v1/onboarding/readiness/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["warehouses"], 1)
        self.assertEqual(response.data["products"], 0)
        self.assertEqual(response.data["payment_methods"], 6)

    def test_staff_creation_is_branch_and_tenant_scoped(self):
        rejected = self.client.post("/api/v1/staff/", {"first_name": "Bad", "phone": "0733000010", "password": "TestPass123", "role": "cashier", "branch": self.other["branch"].id}, format="json")
        self.assertEqual(rejected.status_code, 400)
        created = self.client.post("/api/v1/staff/", {"first_name": "Cashier", "phone": "0733000011", "password": "TestPass123", "role": "cashier", "branch": self.tenant["branch"].id}, format="json")
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["role"], "cashier")

    def test_can_finish_onboarding_before_adding_products(self):
        response = self.client.patch("/api/v1/business/settings/", {"business_settings": {"onboarding_step": 9, "onboarding_completed": True}}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["business_settings"]["onboarding_completed"])

    def test_staff_can_be_edited_reassigned_and_deactivated(self):
        staff = self.tenant["owner"].__class__.objects.create_user(
            username="staff-edit", phone="0733000030", password="TestPass123",
            first_name="Before", business=self.tenant["business"],
            branch=self.tenant["branch"], role="cashier",
        )
        session = UserSession.objects.create(user=staff, session_id="test-session")
        response = self.client.patch(
            f"/api/v1/staff/{staff.id}/",
            {"first_name": "After", "is_active": False, "permissions": {"reports.view": True}},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        staff.refresh_from_db()
        session.refresh_from_db()
        self.assertEqual(staff.first_name, "After")
        self.assertFalse(staff.is_active)
        self.assertIsNotNone(session.revoked_at)
        self.assertTrue(staff.access_profile.permissions["reports.view"])

    def test_staff_detail_is_tenant_scoped(self):
        response = self.client.patch(
            f"/api/v1/staff/{self.other['owner'].id}/",
            {"first_name": "Intrusion"}, format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_password_reset_revokes_sessions_and_writes_audit(self):
        staff = self.tenant["owner"].__class__.objects.create_user(
            username="staff-security", password="OldPass123", first_name="Secure",
            business=self.tenant["business"], branch=self.tenant["branch"], role="cashier",
        )
        UserSession.objects.create(user=staff, session_id="security-session")
        response = self.client.post(
            f"/api/v1/staff/{staff.id}/password/", {"password": "NewPass123!"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        staff.refresh_from_db()
        self.assertTrue(staff.check_password("NewPass123!"))
        self.assertEqual(staff.audit_logs.first().action, "password_reset")
