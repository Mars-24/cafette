import requests
from django.conf import settings


def initiate_mobile_payment(recharge):
    payload = {
        "auth_token": settings.PAYGATE_API_KEY,
        "phone_number": recharge.payment_phone_number,
        "amount": recharge.amount,
        "identifier": str(recharge.id),  # must be unique
        "network": recharge.payment_operator,  # FLOOZ or TMONEY
        "description": f"Recharge card {recharge.card_account.card_number}",
    }

    response = requests.post(
        settings.PAYGATE_PAY_URL,
        json=payload,
        timeout=30
    )

    data = response.json()

    if data.get("status") == 0:
        recharge.reference = data.get("tx_reference")
        recharge.status = "pending"
        recharge.save()
        return True, data
    else:
        recharge.status = "failed"
        recharge.save()
        return False, data