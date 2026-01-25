"""Test configuration and fixtures."""
import os
import pytest
from fastapi.testclient import TestClient

os.environ["ENVIRONMENT"] = "test"

@pytest.fixture
def test_client():
    from src.api.main import app
    with TestClient(app) as client:
        yield client
