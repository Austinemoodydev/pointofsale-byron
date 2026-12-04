import base64
import re
from decimal import Decimal

import requests
from django.conf import settings
from django.utils import timezone
from rest_framework.exceptions import ValidationError


def normalize_phone(value):
    digits = re.sub(r"\D", "", str(value or ""))
    if digits.startswith("0") and len(digits) == 10:
        digits = "254" + digits[1:]
    elif digits.startswith("7") or digits.startswith("1"):
        digits = "254" + digits
    if not re.fullmatch(r"254[17]\d{8}", digits):
        raise ValidationError({"phone_number": "Enter a valid Kenyan M-PESA number."})
    return digits


def initiate_platform_stk(*, phone_number, amount, reference, description):
    required = [
        "PLATFORM_MPESA_SHORTCODE",
        "PLATFORM_MPESA_CONSUMER_KEY",
        "PLATFORM_MPESA_CONSUMER_SECRET",
        "PLATFORM_MPESA_PASSKEY",
        "PLATFORM_MPESA_CALLBACK_TOKEN",
        "DUKAOS_PUBLIC_API_URL",
    ]
    missing = [name for name in required if not getattr(settings, name, "")]
    if missing:
        raise ValidationError(
            "Platform M-PESA billing is not configured on the server."
        )

    environment = settings.PLATFORM_MPESA_ENVIRONMENT
    if environment not in {"sandbox", "production"}:
        raise ValidationError("PLATFORM_MPESA_ENVIRONMENT must be sandbox or production.")
    if settings.PLATFORM_MPESA_ACCOUNT_TYPE not in {"paybill", "till"}:
        raise ValidationError("PLATFORM_MPESA_ACCOUNT_TYPE must be paybill or till.")
    if len(settings.PLATFORM_MPESA_CALLBACK_TOKEN) < 32:
        raise ValidationError("Platform M-PESA callback token must be at least 32 characters.")

    base_url = (
        "https://sandbox.safaricom.co.ke"
        if environment == "sandbox"
        else "https://api.safaricom.co.ke"
    )
    shortcode = settings.PLATFORM_MPESA_SHORTCODE
    timestamp = timezone.localtime().strftime("%Y%m%d%H%M%S")
    password = base64.b64encode(
        f"{shortcode}{settings.PLATFORM_MPESA_PASSKEY}{timestamp}".encode()
    ).decode()
    credentials = base64.b64encode(
        f"{settings.PLATFORM_MPESA_CONSUMER_KEY}:"
        f"{settings.PLATFORM_MPESA_CONSUMER_SECRET}".encode()
    ).decode()

    try:
        token_response = requests.get(
            f"{base_url}/oauth/v1/generate?grant_type=client_credentials",
            headers={"Authorization": f"Basic {credentials}"},
            timeout=15,
        )
        token_response.raise_for_status()
        token = token_response.json().get("access_token")
        if not token:
            raise ValidationError("Daraja did not return an access token.")

        payload = {
            "BusinessShortCode": shortcode,
            "Password": password,
            "Timestamp": timestamp,
            "TransactionType": (
                "CustomerBuyGoodsOnline"
                if settings.PLATFORM_MPESA_ACCOUNT_TYPE == "till"
                else "CustomerPayBillOnline"
            ),
            "Amount": int(Decimal(amount)),
            "PartyA": phone_number,
            "PartyB": shortcode,
            "PhoneNumber": phone_number,
            "CallBackURL": (
                f"{settings.DUKAOS_PUBLIC_API_URL}/api/v1/billing/mpesa/callback/"
                f"{settings.PLATFORM_MPESA_CALLBACK_TOKEN}/"
            ),
            "AccountReference": reference[:12],
            "TransactionDesc": description[:13],
        }
        response = requests.post(
            f"{base_url}/mpesa/stkpush/v1/processrequest",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
            timeout=20,
        )
        response.raise_for_status()
        result = response.json()
    except requests.RequestException as exc:
        raise ValidationError("Could not reach Safaricom M-PESA. Try again shortly.") from exc

    if result.get("ResponseCode") not in {"0", 0} or not result.get("CheckoutRequestID"):
        raise ValidationError(
            result.get("ResponseDescription")
            or result.get("errorMessage")
            or "Safaricom did not accept the STK request."
        )
    return result
