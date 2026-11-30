"""ЛР8, ISSUE-9: предпросмотр кворума GET /meetings/{id}/quorum."""

import pytest


def _commission_with_members(client, n):
    commission_id = client.post("/commissions", json={"name": f"Комиссия {n}"}).json()[
        "id"
    ]
    deputies = []
    for i in range(n):
        dep = client.post("/deputies", json={"full_name": f"Депутат {i}"}).json()["id"]
        client.post(f"/commissions/{commission_id}/members", json={"deputy_id": dep})
        deputies.append(dep)
    return commission_id, deputies


def _meeting(client, commission_id):
    return client.post(
        "/meetings",
        json={
            "commission_id": commission_id,
            "title": "Заседание",
            "scheduled_at": "2026-12-10T10:00:00",
        },
    ).json()["id"]


def _present(client, meeting_id, deputy_id, status="present"):
    client.post(
        f"/meetings/{meeting_id}/attendance",
        json={"deputy_id": deputy_id, "status": status},
    )


def test_preview_shows_missing_quorum_and_does_not_change_meeting(client):
    commission_id, deputies = _commission_with_members(client, 3)
    meeting_id = _meeting(client, commission_id)
    _present(client, meeting_id, deputies[0])
    _present(client, meeting_id, deputies[1], status="absent")

    resp = client.get(f"/meetings/{meeting_id}/quorum")
    assert resp.status_code == 200
    assert resp.json() == {
        "meeting_id": meeting_id,
        "applies": True,
        "members": 3,
        "present": 1,
        "required": 2,
        "has_quorum": False,
    }
    assert client.get(f"/meetings/{meeting_id}").json()["status"] == "scheduled"


def test_preview_agrees_with_holding_the_meeting(client):
    commission_id, deputies = _commission_with_members(client, 4)
    meeting_id = _meeting(client, commission_id)
    for dep in deputies[:2]:
        _present(client, meeting_id, dep)
    assert client.get(f"/meetings/{meeting_id}/quorum").json()["has_quorum"] is False
    held = client.patch(f"/meetings/{meeting_id}/status", json={"status": "held"})
    assert held.status_code == 409

    _present(client, meeting_id, deputies[2])
    preview = client.get(f"/meetings/{meeting_id}/quorum").json()
    assert (preview["present"], preview["required"], preview["has_quorum"]) == (
        3,
        3,
        True,
    )
    held = client.patch(f"/meetings/{meeting_id}/status", json={"status": "held"})
    assert held.status_code == 200


def test_plenary_meeting_has_no_quorum_rule(client):
    meeting_id = client.post(
        "/meetings",
        json={"title": "Пленарное", "scheduled_at": "2026-12-10T10:00:00"},
    ).json()["id"]
    body = client.get(f"/meetings/{meeting_id}/quorum").json()
    assert body["applies"] is False
    assert body["has_quorum"] is True


def test_commission_without_members_has_no_quorum(client):
    commission_id = client.post("/commissions", json={"name": "Пустая"}).json()["id"]
    body = client.get(f"/meetings/{_meeting(client, commission_id)}/quorum").json()
    assert (body["members"], body["has_quorum"]) == (0, False)


@pytest.mark.parametrize("meeting_id", [999999])
def test_unknown_meeting_is_404(client, meeting_id):
    assert client.get(f"/meetings/{meeting_id}/quorum").status_code == 404
