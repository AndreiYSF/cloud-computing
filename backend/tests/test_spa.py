from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.spa import mount_spa


def test_spa_fallback_and_api_404(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path / "index.html").write_text("<html>app</html>")
    (tmp_path.parent / "secret.txt").write_text("nope")

    app = FastAPI()
    mount_spa(app, tmp_path)
    client = TestClient(app)

    assert client.get("/").text == "<html>app</html>"
    assert client.get("/tasks/42").text == "<html>app</html>"
    assert client.get("/assets/app.js").text == "console.log(1)"
    assert client.get("/api/unknown").status_code == 404
    assert "nope" not in client.get("/../secret.txt").text
