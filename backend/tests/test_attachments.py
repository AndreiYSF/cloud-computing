import pytest


@pytest.fixture
def task(client, admin, member):
    ana, _ = member
    project = client.post("/api/projects", json={"name": "P"}, headers=admin[1]).json()
    client.post(f"/api/projects/{project['id']}/members/{ana['id']}", headers=admin[1])
    return client.post(f"/api/projects/{project['id']}/tasks", json={"title": "T"}, headers=admin[1]).json()


def upload(client, headers, task_id, name="raport.txt", data=b"continut", content_type="text/plain"):
    return client.post(f"/api/tasks/{task_id}/attachments", files={"file": (name, data, content_type)}, headers=headers)


def test_upload_list_and_download_via_signed_link(client, member, task, storage):
    _, headers = member
    response = upload(client, headers, task["id"], name="Raport final.txt")
    assert response.status_code == 201
    attachment = response.json()
    assert attachment["file_name"] == "Raport final.txt"
    assert attachment["size"] == 8
    assert attachment["uploader"]["display_name"] == "Ana"

    listed = client.get(f"/api/tasks/{task['id']}/attachments", headers=headers).json()
    assert [a["id"] for a in listed] == [attachment["id"]]

    url = client.get(f"/api/attachments/{attachment['id']}/download", headers=headers).json()["url"]
    file_response = client.get(url)  # no auth header: the signed link is the credential
    assert file_response.status_code == 200
    assert file_response.content == b"continut"
    assert "attachment" in file_response.headers["content-disposition"]


def test_tampered_or_expired_link_rejected(client, member, task, storage):
    _, headers = member
    attachment = upload(client, headers, task["id"]).json()
    url = client.get(f"/api/attachments/{attachment['id']}/download", headers=headers).json()["url"]
    assert client.get(url.replace("sig=", "sig=0")).status_code == 403
    assert client.get(url.replace("expires=", "expires=1")).status_code == 403


def test_outsider_cannot_list_upload_or_download(client, member, other_member, task, storage):
    _, headers = member
    _, outsider = other_member
    attachment = upload(client, headers, task["id"]).json()
    assert client.get(f"/api/tasks/{task['id']}/attachments", headers=outsider).status_code == 404
    assert upload(client, outsider, task["id"]).status_code == 404
    assert client.get(f"/api/attachments/{attachment['id']}/download", headers=outsider).status_code == 404


def test_size_limit_and_empty_file(client, member, task, storage, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)
    _, headers = member
    assert upload(client, headers, task["id"], data=b"x" * (1024 * 1024 + 1)).status_code == 413
    assert upload(client, headers, task["id"], data=b"").status_code == 400


def test_delete_rules_and_blob_cleanup(client, admin, member, other_member, task, storage):
    ana, ana_headers = member
    bogdan, bogdan_headers = other_member
    client.post(f"/api/projects/{task['project_id']}/members/{bogdan['id']}", headers=admin[1])

    attachment = upload(client, ana_headers, task["id"]).json()
    assert client.delete(f"/api/attachments/{attachment['id']}", headers=bogdan_headers).status_code == 403
    assert client.delete(f"/api/attachments/{attachment['id']}", headers=ana_headers).status_code == 204
    assert not [p for p in storage.root.rglob("*") if p.is_file()]

    upload(client, ana_headers, task["id"])
    client.delete(f"/api/tasks/{task['id']}", headers=admin[1])
    assert not [p for p in storage.root.rglob("*") if p.is_file()]
