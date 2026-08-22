from __future__ import annotations

import os
from uuid import uuid4

import psycopg
from fastapi.testclient import TestClient

from nomadgrid.app import create_app
from nomadgrid.identity.auth import DevelopmentHeaderAuthenticator
from nomadgrid.journeys.fake import FakeRoutingProvider


def _headers(subject: str) -> dict[str, str]:
    return {
        "X-Dev-Auth-Subject": subject,
        "X-Dev-Auth-Email": f"{subject}@example.test",
    }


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


def test_public_pilot_config_and_privacy_minimal_event_capture() -> None:
    app = create_app(
        DevelopmentHeaderAuthenticator(),
        routing_provider=FakeRoutingProvider(),
    )
    with TestClient(app) as client:
        config = client.get("/v1/pilot/config")
        assert config.status_code == 200
        assert config.json()["enabled"] is False
        assert config.json()["configured"] is False
        assert config.json()["support_mode"] == "concierge"

        session_id = str(uuid4())
        event = client.post(
            "/v1/pilot/events",
            json={
                "anonymous_session_id": session_id,
                "event_type": "corridor_search_completed",
                "screen": "pilot-test",
                "outcome": "zero_results",
                "latency_ms": 123,
            },
        )
        assert event.status_code == 202

        with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT event_type,screen,outcome,latency_ms FROM pilot_events "
                "WHERE anonymous_session_id=%s",
                (session_id,),
            )
            assert cursor.fetchone() == (
                "corridor_search_completed",
                "pilot-test",
                "zero_results",
                123,
            )


def test_concierge_cases_require_identity_and_reviewer_access() -> None:
    app = create_app(
        DevelopmentHeaderAuthenticator(),
        routing_provider=FakeRoutingProvider(),
    )
    with TestClient(app) as client:
        traveller, _traveller_id = _bootstrap(client, "m15-traveller")
        reviewer, reviewer_id = _bootstrap(client, "m15-reviewer")
        _grant_role(reviewer_id, "moderator")

        anonymous = client.post(
            "/v1/me/pilot/cases",
            json={
                "case_type": "support",
                "severity": "medium",
                "summary": "Anonymous users must not create concierge cases.",
            },
        )
        assert anonymous.status_code in {401, 404}

        created = client.post(
            "/v1/me/pilot/cases",
            headers=traveller,
            json={
                "case_type": "search_gap",
                "severity": "medium",
                "summary": "No suitable verified supply appeared within the route corridor.",
                "resource_type": "journey_trip",
            },
        )
        assert created.status_code == 201
        case_id = created.json()["id"]
        assert created.json()["state"] == "open"

        forbidden = client.get("/v1/admin/pilot/cases", headers=traveller)
        assert forbidden.status_code == 403

        queue = client.get("/v1/admin/pilot/cases", headers=reviewer)
        assert queue.status_code == 200
        assert any(item["id"] == case_id for item in queue.json())

        resolved = client.patch(
            f"/v1/admin/pilot/cases/{case_id}",
            headers=reviewer,
            json={
                "state": "resolved",
                "resolution_note": "Concierge team added a verified fallback option.",
            },
        )
        assert resolved.status_code == 200
        assert resolved.json()["state"] == "resolved"
        assert resolved.json()["resolved_at"] is not None


def test_pilot_metrics_report_search_success_and_open_case_risk() -> None:
    app = create_app(
        DevelopmentHeaderAuthenticator(),
        routing_provider=FakeRoutingProvider(),
    )
    with TestClient(app) as client:
        reviewer, reviewer_id = _bootstrap(client, "m15-metrics-reviewer")
        _grant_role(reviewer_id, "admin")
        traveller, _ = _bootstrap(client, "m15-metrics-traveller")

        sessions = [str(uuid4()) for _ in range(3)]
        outcomes = ["results", "results", "zero_results"]
        for session_id, outcome in zip(sessions, outcomes, strict=True):
            response = client.post(
                "/v1/pilot/events",
                json={
                    "anonymous_session_id": session_id,
                    "event_type": "corridor_search_completed",
                    "outcome": outcome,
                },
            )
            assert response.status_code == 202

        critical = client.post(
            "/v1/me/pilot/cases",
            headers=traveller,
            json={
                "case_type": "safety",
                "severity": "critical",
                "summary": "Critical supervised-pilot safety issue needs immediate review.",
            },
        )
        assert critical.status_code == 201

        metrics = client.get("/v1/admin/pilot/metrics?window_days=14", headers=reviewer)
        assert metrics.status_code == 200
        payload = metrics.json()
        assert payload["corridor_searches"] >= 3
        assert payload["corridor_zero_results"] >= 1
        assert 0 <= payload["search_success_rate"] <= 1
        assert payload["critical_open_cases"] >= 1
        assert payload["open_cases"] >= payload["critical_open_cases"]
