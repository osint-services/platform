"""Cross-provider checks for profile lookups and dataset platform ids.

These run the pinned profile_search and dataset_service code together, with
provider HTTP calls mocked, so they never spend provider credits.
"""
import importlib
import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dataset_service.platforms import ALIASES, normalize_platform, platform_from_url
from dataset_service.server import create_app as create_dataset_app

PROVIDER_ENV = (
    "TWEEPY_BEARER_TOKEN",
    "BEARER_TOKEN",
    "INSTAGRAM_ACCESS_TOKEN",
    "INSTAGRAM_BUSINESS_ACCOUNT_ID",
    "INSTAGRAM_GRAPH_API_VERSION",
    "INSTAGRAM_APP_SECRET",
)
X_PROFILE = {"data": {"id": "100", "name": "Shared Handle", "username": "shared_handle"}}
INSTAGRAM_PROFILE = {"business_discovery": {
    "id": "17841400000000001",
    "username": "shared_handle",
    "name": "Shared Handle",
    "biography": "Synthetic business account.",
    "followers_count": 10,
}}


@pytest.fixture
def profile_app(monkeypatch):
    for name in PROVIDER_ENV:
        monkeypatch.delenv(name, raising=False)
    return importlib.import_module("profile_search.server").app


def configure(monkeypatch, *, x=False, instagram=False):
    if x:
        monkeypatch.setenv("TWEEPY_BEARER_TOKEN", "fixture-x-token")
    if instagram:
        monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", "fixture-instagram-token")
        monkeypatch.setenv("INSTAGRAM_BUSINESS_ACCOUNT_ID", "17841400000000000")


def mock_providers(monkeypatch):
    calls = []

    def handler(request):
        calls.append(request.url.host)
        if request.url.host == "api.x.com":
            return httpx.Response(200, json=X_PROFILE)
        if request.url.host == "graph.facebook.com":
            return httpx.Response(200, json=INSTAGRAM_PROFILE)
        return httpx.Response(500)

    transport = httpx.MockTransport(handler)

    def request(url, **kwargs):
        with httpx.Client(transport=transport, timeout=kwargs.pop("timeout")) as client:
            return client.get(url, **kwargs)

    monkeypatch.setattr(httpx, "get", request)
    return calls


@pytest.mark.parametrize("x,instagram,expected_status", [
    (False, False, 503),
    (True, False, 200),
    (False, True, 200),
    (True, True, 200),
])
def test_readiness_covers_every_provider_combination(profile_app, monkeypatch, x, instagram, expected_status):
    configure(monkeypatch, x=x, instagram=instagram)
    with TestClient(profile_app) as client:
        response = client.get("/readyz")
    assert response.status_code == expected_status
    providers = response.json()["providers"]
    assert {platform: status["configured"] for platform, status in providers.items()} == {
        "x": x,
        "instagram": instagram,
    }
    if expected_status == 503:
        assert "TWEEPY_BEARER_TOKEN is missing" in response.json()["detail"]


def test_both_providers_return_the_same_record_shape(profile_app, monkeypatch):
    configure(monkeypatch, x=True, instagram=True)
    calls = mock_providers(monkeypatch)
    with TestClient(profile_app) as client:
        x = client.get("/focus", params={"url": "https://twitter.com/shared_handle"})
        instagram = client.get("/focus", params={"url": "https://www.instagram.com/shared_handle/"})
    assert calls == ["api.x.com", "graph.facebook.com"]
    assert x.status_code == instagram.status_code == 200
    x, instagram = x.json(), instagram.json()
    common = list(x)[:14]
    assert list(instagram)[:14] == common
    assert (x["platform"], x["profile_url"]) == ("x", "https://x.com/shared_handle")
    assert (instagram["platform"], instagram["profile_url"]) == (
        "instagram",
        "https://www.instagram.com/shared_handle/",
    )


def test_unconfigured_and_unsupported_lookups_never_reach_a_provider(profile_app, monkeypatch):
    configure(monkeypatch, x=True)
    calls = mock_providers(monkeypatch)
    with TestClient(profile_app) as client:
        instagram = client.get("/focus", params={"url": "https://www.instagram.com/shared_handle/"})
        unsupported = client.get("/focus", params={"url": "https://github.com/shared_handle"})
    assert calls == []
    assert instagram.status_code == 503
    assert "INSTAGRAM_ACCESS_TOKEN" in instagram.json()["detail"]
    assert unsupported.status_code == 400


def test_dataset_platform_ids_match_live_provider_ids(profile_app):
    registry = importlib.import_module("profile_search.providers").default_registry()
    for platform, provider in registry.providers.items():
        assert ALIASES[platform] == platform
        assert normalize_platform(provider.display_name) == platform
        for host in provider.hosts:
            assert platform_from_url(f"https://{host}/shared_handle") == platform


def test_dataset_and_live_results_can_be_matched_by_platform(profile_app, monkeypatch, tmp_path):
    configure(monkeypatch, x=True, instagram=True)
    mock_providers(monkeypatch)
    datasets = TestClient(create_dataset_app(tmp_path / "datasets.db"))
    imported = datasets.post("/datasets/import", json={
        "name": "Mixed",
        "record_type": "profile",
        "mapping": {"username": "handle", "platform": "network", "profile_url": "url"},
        "rows": [
            {"handle": "shared_handle", "network": "Twitter"},
            {"handle": "shared_handle", "network": "", "url": "https://instagram.com/shared_handle"},
        ],
    })
    assert imported.status_code == 201

    with TestClient(profile_app) as client:
        for url in ("https://x.com/shared_handle", "https://www.instagram.com/shared_handle/"):
            live = client.get("/focus", params={"url": url}).json()
            records = datasets.get(
                "/datasets/search/profiles",
                params={"query": live["username"], "platform": live["platform"]},
            ).json()["records"]
            assert [record["platform_id"] for record in records] == [live["platform"]]


def test_compose_passes_instagram_settings_to_profile_search():
    compose = (ROOT / "docker-compose.yml").read_text()
    profile_search = compose.split("\n  profile_search:\n", 1)[1].split("\n  phone_search:\n", 1)[0]
    for name in (
        "INSTAGRAM_ACCESS_TOKEN",
        "INSTAGRAM_BUSINESS_ACCOUNT_ID",
        "INSTAGRAM_GRAPH_API_VERSION",
        "INSTAGRAM_APP_SECRET",
    ):
        assert f"- {name}=${{{name}:-}}" in profile_search
