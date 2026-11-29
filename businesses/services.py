from .models import BusinessSettings, CashPOSSettings, ReceiptSettings, TaxSettings


def provision_business_settings(*, business):
    business_settings, _ = BusinessSettings.objects.get_or_create(
        business=business,
        defaults={
            "timezone": "Africa/Nairobi",
            "invoice_prefix": "INV",
            "receipt_prefix": "RCP",
            "next_invoice_number": 1,
            "next_receipt_number": 1,
        },
    )
    receipt_settings, _ = ReceiptSettings.objects.get_or_create(
        business=business,
        defaults={
            "show_business_name": True,
            "receipt_footer": "Thank you for shopping with us.",
            "paper_size": "80mm",
            "show_phone": True,
            "show_address": True,
        },
    )
    tax_settings, _ = TaxSettings.objects.get_or_create(
        business=business,
        defaults={
            "tax_enabled": False,
            "default_tax_rate": 0,
            "prices_include_tax": False,
            "tax_name": "VAT",
        },
    )
    cash_pos_settings, _ = CashPOSSettings.objects.get_or_create(
        business=business,
        defaults={
            "require_open_shift": True,
            "allow_negative_stock": False,
            "cash_out_approval_threshold": 5000,
            "require_cash_out_approval": True,
        },
    )
    return {
        "business_settings": business_settings,
        "receipt_settings": receipt_settings,
        "tax_settings": tax_settings,
        "cash_pos_settings": cash_pos_settings,
    }
