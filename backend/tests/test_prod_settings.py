"""Production settings, loaded in a fresh process as the container does."""

import os
import subprocess
import sys

import pytest

CHECK = """
import django; django.setup()
from django.test import Client
print(Client().get("/health/live/", headers={"host": "%s"}).status_code)
"""


@pytest.mark.parametrize(("host", "status"), [("127.0.0.1:8000", 200), ("backend:8000", 200), ("api.example.uz", 200), ("evil.example", 400)])
def test_health_check_hosts(host, status):
    env = os.environ | {
        "DJANGO_SETTINGS_MODULE": "config.settings.prod", "DJANGO_ALLOWED_HOSTS": "api.example.uz",
        "DJANGO_SECRET_KEY": "k" * 50, "JWT_SIGNING_KEY": "j" * 50, "CLICK_GATEWAY": "integrations.click_api.gateways.UnconfiguredClickGateway",
    }
    result = subprocess.run([sys.executable, "-c", CHECK % host], env=env, capture_output=True, text=True, check=True)
    assert result.stdout.split()[-1] == str(status)
