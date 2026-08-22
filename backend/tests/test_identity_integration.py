from __future__ import annotations

from fastapi.testclient import TestClient

from nomadgrid.app import create_app
from nomadgrid.identity.auth import DevelopmentHeaderAuthenticator


def _headers(subject: str, email: str) -> dict[str, str]:
    return {
        "X-Dev-Auth-Subject": subject,
        "X-Dev-Auth-Email": email,
    }


def test_identity_profile_role_and_vehicle_flow() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    alice = _headers("identity-test-alice", "alice@example.test")
    bob = _headers("identity-test-bob", "bob@example.test")

    with TestClient(app) as client:
        first = client.post("/v1/me/bootstrap", headers=alice)
        assert first.status_code == 200
        first_body = first.json()
        assert first_body["roles"] == ["traveller"]

        repeated = client.post("/v1/me/bootstrap", headers=alice)
        assert repeated.status_code == 200
        assert repeated.json()["id"] == first_body["id"]

        host = client.post("/v1/me/roles", headers=alice, json={"role": "host"})
        assert host.status_code == 200
        assert host.json()["roles"] == ["host", "traveller"]

        profile = client.patch(
            "/v1/me/profile",
            headers=alice,
            json={"display_name": "Alice Traveller", "locale": "en-IN"},
        )
        assert profile.status_code == 200
        assert profile.json()["display_name"] == "Alice Traveller"
        assert profile.json()["onboarding_state"] == "profile_complete"

        vehicle = client.post(
            "/v1/me/vehicles",
            headers=alice,
            json={
                "kind": "campervan",
                "nickname": "Trail One",
                "height_cm": 280,
                "width_cm": 205,
                "length_cm": 550,
                "weight_kg": 3200,
                "registration_country": "IN",
                "registration_suffix": "1234",
            },
        )
        assert vehicle.status_code == 201
        vehicle_id = vehicle.json()["id"]

        bob_bootstrap = client.post("/v1/me/bootstrap", headers=bob)
        assert bob_bootstrap.status_code == 200
        forbidden_by_ownership = client.get(f"/v1/me/vehicles/{vehicle_id}", headers=bob)
        assert forbidden_by_ownership.status_code == 404
        assert forbidden_by_ownership.json()["error"]["code"] == "VEHICLE_NOT_FOUND"

        owner_read = client.get(f"/v1/me/vehicles/{vehicle_id}", headers=alice)
        assert owner_read.status_code == 200
        assert owner_read.json()["nickname"] == "Trail One"

        archive = client.delete(f"/v1/me/vehicles/{vehicle_id}", headers=alice)
        assert archive.status_code == 204
        missing_after_archive = client.get(f"/v1/me/vehicles/{vehicle_id}", headers=alice)
        assert missing_after_archive.status_code == 404


def test_unconfigured_managed_auth_fails_closed() -> None:
    app = create_app()
    with TestClient(app) as client:
        response = client.post("/v1/me/bootstrap")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "AUTH_PROVIDER_NOT_CONFIGURED"
