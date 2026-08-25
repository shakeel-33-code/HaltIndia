from __future__ import annotations

import os

import psycopg
from fastapi.testclient import TestClient

from nomadgrid.app import create_app
from nomadgrid.identity.auth import DevelopmentHeaderAuthenticator


def _headers(subject: str) -> dict[str, str]:
    return {"X-Dev-Auth-Subject": subject, "X-Dev-Auth-Email": f"{subject}@example.test"}


def _database_url() -> str:
    return os.environ.get("DATABASE_URL","postgresql+psycopg://nomadgrid:nomadgrid_local_only@localhost:5432/nomadgrid").replace("postgresql+psycopg://","postgresql://")


def _grant_admin(user_id: str) -> None:
    with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
        cursor.execute("INSERT INTO user_roles (user_id,role) VALUES (%s,'admin') ON CONFLICT DO NOTHING",(user_id,))
        connection.commit()


def test_production_readiness_requires_verified_integrations() -> None:
    app=create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        headers=_headers("m29-admin")
        user=client.post("/v1/me/bootstrap",headers=headers).json()
        _grant_admin(user["id"])
        unauthorized=client.get("/v1/admin/production-readiness/attestations",headers=_headers("m29-user"))
        assert unauthorized.status_code == 403
        for kind in ("identity","routing","payments","storage","observability"):
            response=client.post("/v1/admin/production-readiness/attestations",headers=headers,json={"environment":"local","integration_kind":kind,"provider_name":f"m29-{kind}","state":"verified","config_fingerprint":f"configuration-{kind}","evidence_ref":f"evidence://m29/{kind}"})
            assert response.status_code == 201
            assert len(response.json()["config_fingerprint"]) == 64
            assert response.json()["config_fingerprint"] != f"configuration-{kind}"
        snapshot=client.post("/v1/admin/production-readiness/snapshots",headers=headers)
        assert snapshot.status_code == 201
        body=snapshot.json()
        assert body["identity_ready"] is True
        assert body["routing_ready"] is True
        assert body["payments_ready"] is True
        assert body["storage_ready"] is True
        assert body["observability_ready"] is True
        assert body["production_ready"] is False
        assert "no_active_corridor" in body["blockers"] or body["active_corridors"] > 0
        latest=client.get("/v1/admin/production-readiness/snapshots/latest",headers=headers)
        assert latest.status_code == 200
        assert latest.json()["id"] == body["id"]
