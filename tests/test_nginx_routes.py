from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_nginx_uses_docker_dns_for_runtime_service_resolution():
    config = (ROOT / "nginx.conf").read_text(encoding="utf-8")

    assert "resolver 127.0.0.11" in config
    for service, address in {
        "profile_checker": "profile_checker:8000",
        "profile_search": "profile_search:8000",
        "phone_search": "127.0.0.1:8003",
        "dataset_service": "127.0.0.1:8001",
        "social_mapping": "127.0.0.1:8002",
    }.items():
        assert f"set ${service}_upstream {address};" in config
        assert f"proxy_pass http://${service}_upstream" in config


def test_nginx_keeps_health_and_application_routes_separate():
    config = (ROOT / "nginx.conf").read_text(encoding="utf-8")

    assert "location = /scan/healthz" in config
    assert "location /scan/" in config
    assert "location = /focus/healthz" in config
    assert "location = /focus/readyz" in config
    assert "location /focus" in config
    assert "location = /phone_search/healthz" in config
    assert "location /phone_search" in config
    assert "proxy_pass http://$phone_search_upstream/lookup/caller-name$is_args$args;" in config
    assert "location = /datasets/healthz" in config
    assert "location /datasets" in config
    assert "location /map/" in config
    assert "location = /search/tweets" in config
    assert "proxy_pass http://$social_mapping_upstream/search/tweets$is_args$args;" in config


def test_larger_request_limit_is_scoped_to_dataset_imports():
    config = (ROOT / "nginx.conf").read_text(encoding="utf-8")
    import_location = config.split("location = /datasets/import {", 1)[1].split("}", 1)[0]
    assert "client_max_body_size 16m;" in import_location
    assert config.count("client_max_body_size") == 1


def test_only_authenticated_phone_lookup_receives_the_provider_token():
    config = (ROOT / "nginx.conf").read_text()
    for block in config.split("        location ")[1:]:
        route = block.partition(" {")[0]
        if route.endswith(("/healthz", "/readyz")):
            assert "desktop-auth.inc" not in block
        else:
            assert "desktop-auth.inc" in block
        if route == "/phone_search":
            assert "phone-auth.inc" in block
        else:
            assert "phone-auth.inc" not in block
            assert 'proxy_set_header Authorization "";' in block
