from fastapi.testclient import TestClient

from nomadgrid.app import create_app


def test_readiness_against_postgis() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/health/ready")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["database"] == "ok"
    assert payload["postgis"]
