from fastapi.testclient import TestClient
from app.main import app
client = TestClient(app)


def test_health_check():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()=={
        "status":"ok",
        "service":"TeamFlow API"
    }


def test_create_task():
    response = client.post("/api/v1/tasks",
        json={
            "title": "Learn Pytest",
            "description": "Write our first automated test",
            "priority": "high"
        })
    assert response.status_code==201
    data=response.json()