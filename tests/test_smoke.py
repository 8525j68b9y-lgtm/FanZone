from fastapi.testclient import TestClient
import main

client = TestClient(main.app)

def test_home():
    r = client.get("/")
    assert r.status_code == 200

def test_matches_api():
    r = client.get("/api/matches")
    assert r.status_code == 200
    assert isinstance(r.json(), list)

def test_live_api():
    r = client.get("/api/matches/live")
    assert r.status_code == 200

def test_openapi():
    r = client.get("/openapi.json")
    assert r.status_code == 200
