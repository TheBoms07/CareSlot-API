import os

import httpx
from dotenv import load_dotenv

load_dotenv()

PAYSTACK_SECRET_KEY = os.getenv("PAYSTACK_SECRET_KEY")

PAYSTACK_BASE_URL = "https://api.paystack.co"


async def initialize_payment(
    email: str,
    amount: int,
    reference: str,
):
    if not PAYSTACK_SECRET_KEY:
        raise RuntimeError("Paystack secret key is not configured")

    headers = {
        "Authorization": f"Bearer {PAYSTACK_SECRET_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "email": email,
        "amount": amount,
        "currency": "NGN",
        "reference": reference,
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            f"{PAYSTACK_BASE_URL}/transaction/initialize",
            json=payload,
            headers=headers,
        )

    response.raise_for_status()

    result = response.json()

    if not result.get("status"):
        raise RuntimeError("Paystack could not initialize the payment")

    return result["data"]


async def verify_payment(reference: str):
    if not PAYSTACK_SECRET_KEY:
        raise RuntimeError("Paystack secret key is not configured")

    headers = {
        "Authorization": f"Bearer {PAYSTACK_SECRET_KEY}",
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(
            f"{PAYSTACK_BASE_URL}/transaction/verify/{reference}",
            headers=headers,
        )

    response.raise_for_status()

    result = response.json()

    if not result.get("status"):
        raise RuntimeError("Paystack could not verify the payment")

    return result["data"]
