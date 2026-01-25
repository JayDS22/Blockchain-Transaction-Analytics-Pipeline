"""API unit tests."""
import pytest

def test_health_check(test_client):
    response = test_client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"

def test_list_transactions(test_client):
    response = test_client.get("/api/v1/transactions/")
    assert response.status_code == 200
    assert "transactions" in response.json()

def test_get_wallet_profile(test_client):
    response = test_client.get("/api/v1/wallets/0x" + "a" * 40)
    assert response.status_code == 200
    assert "address" in response.json()

def test_get_network_metrics(test_client):
    response = test_client.get("/api/v1/analytics/network/metrics")
    assert response.status_code == 200

def test_classify_wallet(test_client):
    response = test_client.get("/api/v1/ml/classify/0x" + "a" * 40)
    assert response.status_code == 200
    assert "classification" in response.json()

def test_list_models(test_client):
    response = test_client.get("/api/v1/ml/models")
    assert response.status_code == 200
    assert len(response.json()) > 0
