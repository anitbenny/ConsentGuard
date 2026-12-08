from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from common.crypto_utils import load_or_create_sk, pub_b64
from config import ROOT, Settings
from consent_service.app import create_app

(ROOT / "runs").mkdir(exist_ok=True)


@pytest.fixture
def key(tmp_path):
    return load_or_create_sk(tmp_path / "holder.bin")


@pytest.fixture
def settings(tmp_path):
    return replace(Settings.from_env(), run_dir=tmp_path, admin_token="test-admin",
                   processor_tokens={"delivery": "test-delivery", "analytics": "test-analytics"}, test_hooks=True)


@pytest.fixture
def api(settings):
    with TestClient(create_app(settings)) as client:
        yield client


@pytest.fixture
def consent_request(api, key):
    sid = api.post("/login", json={"pid": "P001"}).json()["sid"]
    return {"sid": sid, "purpose": "analytics", "aud": "analytics", "categories": ["order_history"],
            "notice_version": 3, "action": "agree", "holder_pub": pub_b64(key)}
