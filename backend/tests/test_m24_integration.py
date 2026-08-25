from __future__ import annotations

import os

import psycopg
from fastapi.testclient import TestClient

from nomadgrid.app import create_app
from nomadgrid.identity.auth import DevelopmentHeaderAuthenticator


def _headers(subject: str) -> dict[str, str]:
    return {"X-Dev-Auth-Subject": subject, "X-Dev-Auth-Email": f"{subject}@example.test"}


def _database_url() -> str:
    return os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://nomadgrid:nomadgrid_local_only@localhost:5432/nomadgrid",
    ).replace("postgresql+psycopg://", "postgresql://")


def _bootstrap(client: TestClient, subject: str) -> tuple[dict[str, str], str]:
    headers = _headers(subject)
    response = client.post("/v1/me/bootstrap", headers=headers)
    assert response.status_code == 200
    return headers, response.json()["id"]


def _grant_role(user_id: str, role: str) -> None:
    with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO user_roles (user_id,role) VALUES (%s,%s) ON CONFLICT DO NOTHING",
            (user_id, role),
        )
        connection.commit()


def test_multicorridor_operations_queue_and_health_snapshot() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        admin_headers, admin_id = _bootstrap(client, "m24-admin")
        owner_headers, owner_id = _bootstrap(client, "m24-owner")
        _grant_role(admin_id, "admin")

        first = client.post(
            "/v1/admin/activation/corridors",
            headers=admin_headers,
            json={
                "code": "m24-a",
                "version": 1,
                "name": "M24 Corridor A",
                "acquisition_cohort": "controlled",
                "min_latitude": 10.0,
                "min_longitude": 70.0,
                "max_latitude": 11.0,
                "max_longitude": 71.0,
            },
        )
        assert first.status_code == 201
        corridor_id = first.json()["id"]

        second = client.post(
            "/v1/admin/activation/corridors",
            headers=admin_headers,
            json={
                "code": "m24-b",
                "version": 1,
                "name": "M24 Corridor B",
                "acquisition_cohort": "controlled",
                "min_latitude": 12.0,
                "min_longitude": 72.0,
                "max_latitude": 13.0,
                "max_longitude": 73.0,
            },
        )
        assert second.status_code == 201

        assigned = client.put(
            f"/v1/admin/operations/corridors/{corridor_id}/owners/operations",
            headers=admin_headers,
            json={"user_id": owner_id},
        )
        assert assigned.status_code == 200
        assert assigned.json()["user_id"] == owner_id

        scan = client.post(
            f"/v1/admin/operations/corridors/{corridor_id}/scan",
            headers=admin_headers,
        )
        assert scan.status_code == 200
        assert scan.json()["created_items"] == 6
        assert scan.json()["active_items"] == 6

        scan_again = client.post(
            f"/v1/admin/operations/corridors/{corridor_id}/scan",
            headers=admin_headers,
        )
        assert scan_again.status_code == 200
        assert scan_again.json()["created_items"] == 0

        health = client.post(
            f"/v1/admin/operations/corridors/{corridor_id}/health-snapshots?window_days=14",
            headers=admin_headers,
        )
        assert health.status_code == 201
        assert health.json()["health_state"] == "blocked"
        assert "corridor_not_active" in health.json()["blockers"]
        assert health.json()["open_work_items"] == 6

        items = client.get(
            f"/v1/admin/operations/work-items?corridor_id={corridor_id}",
            headers=admin_headers,
        )
        assert items.status_code == 200
        assert len(items.json()) == 6
        item_id = items.json()[0]["id"]
        resolved = client.patch(
            f"/v1/admin/operations/work-items/{item_id}",
            headers=admin_headers,
            json={"state": "resolved"},
        )
        assert resolved.status_code == 200
        assert resolved.json()["state"] == "resolved"

        public = client.get("/v1/operations/active-corridors", headers=owner_headers)
        assert public.status_code == 200
        assert public.json() == []
