from fastapi.testclient import TestClient


def test_health_and_roles(monkeypatch):
    monkeypatch.setenv("STAFF_API_KEY", "staff-secret")
    from agent_service.api import app
    c = TestClient(app)
    assert c.get("/health").json()["ok"]
    ask = {"session_id": "api-1", "message": "Where is SL-10482?"}
    assert "email" in c.post("/chat", json=ask).json()["reply"]                       # a customer must give the email
    staff = c.post("/chat", json={**ask, "session_id": "api-2"}, headers={"X-API-Key": "staff-secret"}).json()
    assert "UPS" in staff["reply"]                                                     # staff can look it up
    assert c.post("/chat", json={"session_id": "x", "message": ""}).status_code == 422
    assert "supervisor" in c.get("/graph").text
