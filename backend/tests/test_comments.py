def test_members_comment_outsiders_cannot(client, admin, member, other_member):
    member_user, member_headers = member
    _, outsider_headers = other_member
    project = client.post("/api/projects", json={"name": "P"}, headers=admin[1]).json()
    client.post(f"/api/projects/{project['id']}/members/{member_user['id']}", headers=admin[1])
    task = client.post(f"/api/projects/{project['id']}/tasks", json={"title": "T"}, headers=admin[1]).json()
    url = f"/api/tasks/{task['id']}/comments"

    assert client.post(url, json={"body": "  Salut!  "}, headers=member_headers).status_code == 201
    assert client.post(url, json={"body": "Răspuns"}, headers=admin[1]).status_code == 201
    assert client.post(url, json={"body": "   "}, headers=member_headers).status_code == 422

    comments = client.get(url, headers=member_headers).json()
    assert [(c["author"]["display_name"], c["body"]) for c in comments] == [("Ana", "Salut!"), ("Admin", "Răspuns")]

    assert client.get(url, headers=outsider_headers).status_code == 404
    assert client.post(url, json={"body": "x"}, headers=outsider_headers).status_code == 404
