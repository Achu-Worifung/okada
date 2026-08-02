"""End-to-end smoke test against a running OkadaDrop API.

Exercises the full sender journey + live tracking over WebSocket:
OTP login -> create delivery (priced) -> connect tracking WS -> advance the
lifecycle and assert each transition is pushed live -> delivered.

Run the server first, then: python scripts/smoke_test.py
"""
from __future__ import annotations

import asyncio
import json

import httpx
import websockets

BASE = "http://127.0.0.1:8000/api/v1"
WS_BASE = "ws://127.0.0.1:8000/api/v1"
PHONE = "+233241234567"


async def main() -> None:
    async with httpx.AsyncClient(base_url=BASE, timeout=10) as client:
        health = await httpx.AsyncClient().get("http://127.0.0.1:8000/health")
        assert health.json() == {"status": "ok"}, health.text
        print("health: ok")

        await client.post("/auth/otp/request", json={"phone": PHONE})
        verify = await client.post("/auth/otp/verify", json={"phone": PHONE, "code": "000000"})
        token = verify.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        print("auth: token acquired, user role =", verify.json()["user"]["role"])

        booking = {
            "pickup_address": "Osu — Oxford Street, Accra",
            "pickup_lat": 5.5560, "pickup_lng": -0.1820,
            "dropoff_address": "East Legon — A&C Mall, Accra",
            "dropoff_lat": 5.6360, "dropoff_lng": -0.1530,
            "package_size": "small",
            "package_description": "Documents and a phone charger",
            "recipient_name": "Ama Mensah",
            "recipient_phone": "+233209876543",
            "payment_method": "paystack",
        }
        created = await client.post("/deliveries", json=booking, headers=headers)
        delivery = created.json()
        did = delivery["id"]
        print(f"delivery: created {did[:8]} status={delivery['status']} "
              f"distance={delivery['distance_km']}km total={delivery['total_fare']} "
              f"payment={delivery['payment_status']}")

        # Connect tracking WS (replays the 'pending' history event on connect).
        received: list[str] = []
        async with websockets.connect(f"{WS_BASE}/track/{did}?token={token}") as ws:
            first = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
            received.append(first["status"])
            print("ws: replayed history ->", first["status"])

            # Advance the lifecycle; each push should arrive live.
            for status in ["accepted", "picked_up", "in_transit", "delivered"]:
                await client.post(
                    f"/deliveries/{did}/status", json={"status": status}, headers=headers
                )
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
                received.append(msg["status"])
                print("ws: live update ->", msg["status"])

        assert received == ["pending", "accepted", "picked_up", "in_transit", "delivered"], received

        final = await client.get(f"/deliveries/{did}", headers=headers)
        assert final.json()["status"] == "delivered"
        assert final.json()["payment_status"] == "paid"
        print("\nSMOKE TEST PASSED - full sender flow + live WS tracking verified")


if __name__ == "__main__":
    asyncio.run(main())
