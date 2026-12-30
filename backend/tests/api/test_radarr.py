import responses

BODY = {"name": "Films", "url": "http://radarr:7878", "api_key": "radarr-secret-key"}


def test_create_masks_the_key_and_lists(api):
    created = api.post("/api/v1/radarr", json=BODY)
    assert created.status_code == 201
    assert created.get_json()["api_key"] == "***-key"
    assert "radarr-secret-key" not in str(api.get("/api/v1/radarr").get_json())


def test_duplicate_name_is_409_and_bad_url_is_400(api):
    api.post("/api/v1/radarr", json=BODY)
    assert api.post("/api/v1/radarr", json=BODY).status_code == 409
    assert (
        api.post("/api/v1/radarr", json={**BODY, "name": "x", "url": "ftp://x"}).status_code == 400
    )


@responses.activate
def test_test_endpoint_reports_the_version_or_the_radarr_error(api):
    responses.get("http://radarr:7878/api/v3/system/status", json={"version": "5.1"})
    ok = api.post("/api/v1/radarr/test", json={"url": BODY["url"], "api_key": "k"})
    assert ok.get_json() == {"ok": True, "version": "5.1"}
    responses.replace(responses.GET, "http://radarr:7878/api/v3/system/status", status=401)
    bad = api.post("/api/v1/radarr/test", json={"url": BODY["url"], "api_key": "k"})
    assert bad.status_code == 502
    assert bad.get_json()["error"]["message"] == "Radarr rejected the API key"


def test_patch_sync_and_delete(api):
    rid = api.post("/api/v1/radarr", json=BODY).get_json()["id"]
    assert (
        api.patch(f"/api/v1/radarr/{rid}", json={"enabled": False}).get_json()["enabled"] is False
    )
    assert api.post(f"/api/v1/radarr/{rid}/sync").status_code == 202
    assert api.delete(f"/api/v1/radarr/{rid}").status_code == 204
    assert api.post(f"/api/v1/radarr/{rid}/sync").status_code == 404
