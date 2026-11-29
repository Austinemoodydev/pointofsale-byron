from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.services import onboard_business
from businesses.services import provision_business_settings


User = get_user_model()


class BusinessConfigurationTests(TestCase):
    def onboard(self, suffix):
        return onboard_business(
            business_name=f"Shop {suffix}",
            owner_first_name="Owner",
            owner_last_name=suffix,
            phone=f"07000000{suffix}",
            password="TestPass123",
            branch_name=f"Branch {suffix}",
        )

    def test_onboarding_provisions_business_receipt_currency_and_tax_defaults(self):
        result = self.onboard("01")

        self.assertEqual(result["business"].currency, "KES")
        self.assertEqual(result["business_settings"].timezone, "Africa/Nairobi")
        self.assertEqual(result["business_settings"].invoice_prefix, "INV")
        self.assertEqual(result["business_settings"].receipt_prefix, "RCP")
        self.assertTrue(result["receipt_settings"].show_business_name)
        self.assertEqual(result["receipt_settings"].paper_size, "80mm")
        self.assertFalse(result["tax_settings"].tax_enabled)
        self.assertFalse(result["tax_settings"].prices_include_tax)
        self.assertTrue(result["cash_pos_settings"].require_open_shift)
        self.assertEqual(
            str(result["cash_pos_settings"].cash_out_approval_threshold),
            "5000",
        )

    def test_provisioning_does_not_overwrite_existing_settings(self):
        result = self.onboard("02")
        receipt = result["receipt_settings"]
        receipt.receipt_footer = "Custom footer"
        receipt.save()

        provisioned = provision_business_settings(business=result["business"])

        self.assertEqual(provisioned["receipt_settings"].receipt_footer, "Custom footer")

    def test_api_is_tenant_scoped_and_cashier_cannot_update(self):
        tenant_a = self.onboard("03")
        tenant_b = self.onboard("04")
        client = APIClient()
        client.force_authenticate(tenant_a["owner"])

        response = client.patch(
            "/api/v1/business/settings/",
            {
                "business": {"currency": "USD"},
                "receipt_settings": {"receipt_footer": "Tenant A only"},
                "cash_pos_settings": {"cash_out_approval_threshold": "2500.00"},
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["cash_pos_settings"]["cash_out_approval_threshold"],
            "2500.00",
        )
        tenant_b["business"].refresh_from_db()
        tenant_b["receipt_settings"].refresh_from_db()
        self.assertEqual(tenant_b["business"].currency, "KES")
        self.assertNotEqual(
            tenant_b["receipt_settings"].receipt_footer,
            "Tenant A only",
        )
        self.assertFalse(hasattr(tenant_b["business"], "changed_by_tenant_a"))

        cashier = User.objects.create_user(
            username="0700000099",
            phone="0700000099",
            password="TestPass123",
            business=tenant_a["business"],
            branch=tenant_a["branch"],
            role="cashier",
        )
        client.force_authenticate(cashier)
        denied = client.patch(
            "/api/v1/business/settings/",
            {"business": {"currency": "EUR"}},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

    def test_onboarding_progress_is_tenant_scoped_and_validated(self):
        tenant = self.onboard("05")
        client = APIClient()
        client.force_authenticate(tenant["owner"])
        response = client.patch(
            "/api/v1/business/settings/",
            {
                "business_settings": {
                    "onboarding_step": 4,
                    "onboarding_completed": False,
                },
                "branch": {"name": "Central Shop", "town": "Nairobi"},
                "owner": {"first_name": "Updated"},
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["business_settings"]["onboarding_completed"])
        self.assertEqual(response.data["branch"]["name"], "Central Shop")
        self.assertEqual(response.data["owner"]["first_name"], "Updated")

        invalid = client.patch(
            "/api/v1/business/settings/",
            {"business_settings": {"onboarding_step": 10}},
            format="json",
        )
        self.assertEqual(invalid.status_code, 400)

# Create your tests here.
