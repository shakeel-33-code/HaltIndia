from fastapi.testclient import TestClient

from nomadgrid.app import create_app


def test_liveness_and_request_headers() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/health/live", headers={"X-Request-ID": "request-12345678"})
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["x-request-id"] == "request-12345678"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_meta_contract() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/v1/meta")
    assert response.status_code == 200
    assert response.json()["service"] == "nomadgrid-api"
    assert response.json()["api_version"] == "v1"


def test_invalid_request_id_is_replaced() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/health/live", headers={"X-Request-ID": "bad"})
    assert response.status_code == 200
    assert response.headers["x-request-id"] != "bad"
