from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

import psycopg
from fastapi.testclient import TestClient

from nomadgrid.app import create_app
from nomadgrid.identity.auth import DevelopmentHeaderAuthenticator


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


def _approve_parking_listing(listing_id: str) -> None:
    with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
        cursor.execute(
            "UPDATE parking_listings SET state='published',verification_state='approved',"
            "approved_revision=verification_revision WHERE id=%s",
            (listing_id,),
        )
        connection.commit()


def test_professional_host_team_calendar_and_inventory_integrity() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        owner, owner_id = _bootstrap(client, "m23-owner")
        inventory_staff, inventory_staff_id = _bootstrap(client, "m23-inventory")
        finance_staff, finance_staff_id = _bootstrap(client, "m23-finance")
        support_staff, support_staff_id = _bootstrap(client, "m23-support")
        _grant_role(owner_id, "host")

        property_response = client.post(
            "/v1/me/properties",
            headers=owner,
            json={
                "name": "M23 Professional Host Property",
                "property_type": "commercial",
                "address_line1": "1 Operations Road",
                "city": "Bengaluru",
                "region": "Karnataka",
                "country_code": "IN",
                "latitude": 12.9716,
                "longitude": 77.5946,
                "timezone": "Asia/Kolkata",
            },
        )
        assert property_response.status_code == 201
        property_id = property_response.json()["id"]

        listing_response = client.post(
            f"/v1/me/properties/{property_id}/listings",
            headers=owner,
            json={
                "title": "M23 Managed Parking",
                "parking_type": "open_lot",
                "access_24h": True,
                "paved": True,
            },
        )
        assert listing_response.status_code == 201
        listing_id = listing_response.json()["id"]

        inventory_response = client.post(
            f"/v1/me/listings/{listing_id}/inventory",
            headers=owner,
            json={"label": "Professional Bay A"},
        )
        assert inventory_response.status_code == 201
        inventory_id = inventory_response.json()["id"]
        _approve_parking_listing(listing_id)

        org_response = client.post(
            "/v1/me/professional/organizations",
            headers=owner,
            json={"name": "M23 Host Operations", "legal_name": "M23 Host Operations Test"},
        )
        assert org_response.status_code == 201
        organization_id = org_response.json()["id"]
        assert org_response.json()["my_role"] == "owner"

        assigned = client.post(
            f"/v1/me/professional/organizations/{organization_id}/properties/{property_id}",
            headers=owner,
        )
        assert assigned.status_code == 201
        assert assigned.json()["property_id"] == property_id

        for user_id, role in (
            (inventory_staff_id, "inventory"),
            (finance_staff_id, "finance"),
            (support_staff_id, "support"),
        ):
            member = client.put(
                f"/v1/me/professional/organizations/{organization_id}/members",
                headers=owner,
                json={"user_id": user_id, "role": role},
            )
            assert member.status_code == 200
            assert member.json()["role"] == role

        staff_orgs = client.get("/v1/me/professional/organizations", headers=inventory_staff)
        assert staff_orgs.status_code == 200
        assert any(item["id"] == organization_id for item in staff_orgs.json())

        weekly_rules = [
            {"weekday": weekday, "start_local": "00:00:00", "end_local": "00:00:00"}
            for weekday in range(7)
        ]
        rules = client.put(
            f"/v1/me/professional/organizations/{organization_id}/inventory/{inventory_id}/availability",
            headers=inventory_staff,
            json={"rules": weekly_rules},
        )
        assert rules.status_code == 204

        source = client.post(
            f"/v1/me/professional/organizations/{organization_id}/calendar-sources",
            headers=inventory_staff,
            json={
                "inventory_unit_id": inventory_id,
                "name": "External booking channel",
                "source_reference": "provider-account:calendar-1",
            },
        )
        assert source.status_code == 201
        source_id = source.json()["id"]

        starts_at = (datetime.now(UTC) + timedelta(days=10)).replace(
            hour=9, minute=0, second=0, microsecond=0
        )
        ends_at = starts_at + timedelta(hours=4)
        imported = client.put(
            f"/v1/me/professional/calendar-sources/{source_id}/events",
            headers=inventory_staff,
            json={
                "replace_missing": True,
                "events": [
                    {
                        "external_uid": "external-reservation-001",
                        "starts_at": starts_at.isoformat(),
                        "ends_at": ends_at.isoformat(),
                        "summary": "Busy",
                    }
                ],
            },
        )
        assert imported.status_code == 200
        assert imported.json()["imported_events"] == 1

        query = {
            "starts_at": (starts_at + timedelta(minutes=30)).isoformat(),
            "ends_at": (ends_at - timedelta(minutes=30)).isoformat(),
        }
        blocked = client.get(
            f"/v1/search/parking/{listing_id}/availability",
            params=query,
        )
        assert blocked.status_code == 200
        assert blocked.json() == [{"inventory_unit_id": inventory_id, "available": False}]

        paused = client.patch(
            f"/v1/me/professional/calendar-sources/{source_id}",
            headers=inventory_staff,
            json={"state": "paused"},
        )
        assert paused.status_code == 200
        available = client.get(
            f"/v1/search/parking/{listing_id}/availability",
            params=query,
        )
        assert available.status_code == 200
        assert available.json() == [{"inventory_unit_id": inventory_id, "available": True}]

        reactivated = client.patch(
            f"/v1/me/professional/calendar-sources/{source_id}",
            headers=inventory_staff,
            json={"state": "active"},
        )
        assert reactivated.status_code == 200
        blocked_again = client.get(
            f"/v1/search/parking/{listing_id}/availability",
            params=query,
        )
        assert blocked_again.status_code == 200
        assert blocked_again.json()[0]["available"] is False

        calendar_export = client.get(
            f"/v1/me/professional/organizations/{organization_id}/inventory/{inventory_id}/calendar.ics",
            headers=inventory_staff,
        )
        assert calendar_export.status_code == 200
        assert "BEGIN:VCALENDAR" in calendar_export.text
        assert "traveller" not in calendar_export.text.lower()

        forbidden_finance = client.get(
            f"/v1/me/professional/organizations/{organization_id}/dashboard",
            headers=inventory_staff,
        )
        assert forbidden_finance.status_code == 403
        dashboard = client.get(
            f"/v1/me/professional/organizations/{organization_id}/dashboard",
            headers=finance_staff,
        )
        assert dashboard.status_code == 200
        assert dashboard.json()["property_count"] == 1
        assert dashboard.json()["active_inventory_units"] == 1
        assert dashboard.json()["imported_future_blocks"] == 1

        note = client.post(
            f"/v1/me/professional/organizations/{organization_id}/notes",
            headers=support_staff,
            json={"subject_type": "operations", "body": "Follow up on channel inventory sync."},
        )
        assert note.status_code == 201
        notes = client.get(
            f"/v1/me/professional/organizations/{organization_id}/notes",
            headers=support_staff,
        )
        assert notes.status_code == 200
        assert any(item["id"] == note.json()["id"] for item in notes.json())
