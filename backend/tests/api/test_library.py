from sqlalchemy import select

from finalarr.db import models as m


def _add(app, instance, **values):
    with app.extensions["finalarr.db"].session() as s:
        row = m.LibraryFinding(
            instance_id=instance["id"],
            **{"type": "unknown_folder", "key": "/tv/Komi", "items_json": '["Komi"]', **values},
        )
        s.add(row)
        s.commit()
        return row.id


def test_library_lists_findings_and_can_ignore_them(api, app, instance):
    finding = _add(app, instance, report_pending=True)
    _add(app, instance, type="gap", key="1:", items_json='["S01E01"]')
    body = api.get("/api/v1/library").get_json()
    assert [(f["type"], f["title"]) for f in body["findings"]] == [
        ("unknown_folder", "Komi"),
        ("gap", "S01E01"),
    ]
    assert api.get("/api/v1/dashboard").get_json()["library_findings"] == 1
    url = f"/api/v1/library/findings/{finding}"
    assert api.patch(url, json={"ignored": True}).get_json()["ignored"] is True
    assert api.get("/api/v1/dashboard").get_json()["library_findings"] == 0
    assert api.patch(url, json={"ignored": False}).get_json()["ignored"] is False
    with app.extensions["finalarr.db"].session() as s:
        assert not s.get_one(m.LibraryFinding, finding).report_pending
    assert api.patch(url, json={}).status_code == 400
    assert api.patch("/api/v1/library/findings/999", json={"ignored": True}).status_code == 404


def test_check_state_and_request(api, app, instance):
    [check] = api.get("/api/v1/library").get_json()["checks"]
    assert (check["running"], check["checked"]) == (True, None)  # the first run is coming
    with app.extensions["finalarr.db"].session() as s:
        now = m.utcnow()
        s.add(m.LibraryCheck(instance_id=instance["id"], started_at=now, finished_at=now))
        s.commit()
    assert api.get("/api/v1/library").get_json()["checks"][0]["running"] is False
    assert api.post("/api/v1/library/check").status_code == 202
    assert api.get("/api/v1/library").get_json()["checks"][0]["running"] is True
    with app.extensions["finalarr.db"].session() as s:
        assert s.scalar(select(m.LibraryCheck)).requested_at is not None
