import csv
import json
import sqlite3
import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dataset_service.repository import SCHEMA_SQL
from dataset_service.server import create_app


def make_client(tmp_path):
    return TestClient(create_app(tmp_path / "datasets.db"))


def test_health_and_schema_are_available(tmp_path):
    client = make_client(tmp_path)

    assert client.get("/healthz").json() == {"status": "ok"}
    schema = client.get("/datasets/schema/entity")
    assert schema.status_code == 200
    assert schema.json()["record_type"] == "entity"
    assert any(field["key"] == "username" for field in schema.json()["fields"])
    assert schema.json()["identifier_fields"] == [
        "username",
        "profile_url",
        "phone_number",
    ]
    assert any(field["key"] == "latitude" for field in schema.json()["fields"])


def test_entity_import_accepts_sparse_and_combined_identifiers(tmp_path):
    client = make_client(tmp_path)
    response = client.post(
        "/datasets/import",
        json={
            "name": "Combined identity export",
            "filename": "identities.csv",
            "mapping": {
                "username": "handle",
                "phone_number": "mobile",
                "display_name": "name",
                "platform": "network",
                "carrier_name": "carrier",
            },
            "rows": [
                {
                    "handle": "@combined_demo",
                    "mobile": "+1 (202) 555-0101",
                    "name": "Combined Demo",
                    "network": "ExampleNet",
                    "carrier": "Example Wireless",
                },
                {
                    "handle": "",
                    "mobile": "+12025550102",
                    "name": "Phone Only Demo",
                    "carrier": "Example Fiber",
                },
                {"handle": "", "mobile": "", "name": "No identifier"},
            ],
        },
    )

    assert response.status_code == 201
    result = response.json()
    assert result["imported"] == 2
    assert result["rejected"] == 1
    assert result["profile_identifiers"] == 1
    assert result["phone_identifiers"] == 2
    assert "username, profile_url, or phone_number" in result["rejected_rows"][0]["reason"]

    profile = client.get(
        "/datasets/search/profiles", params={"query": "combined_demo"}
    ).json()["records"][0]
    assert profile["name"] == "Combined Demo"
    assert profile["entity"]["phone_numbers"][0]["phone_number"] == "+12025550101"

    phone = client.get(
        "/datasets/search/phones", params={"phone_number": "+12025550101"}
    ).json()["records"][0]
    assert phone["caller_name"] == "Combined Demo"
    assert phone["entity"]["profiles"][0]["username"] == "combined_demo"

    phone_only = client.get(
        "/datasets/search/phones", params={"phone_number": "+12025550102"}
    ).json()["records"][0]
    assert phone_only["entity"]["profiles"] == []

    datasets = client.get("/datasets").json()
    assert datasets[0]["record_type"] == "entity"
    records = client.get(f"/datasets/{result['dataset_id']}/records").json()
    assert records["record_type"] == "entity"
    assert len(records["records"]) == 2


def test_profile_import_preserves_provenance_and_supports_fuzzy_search(tmp_path):
    client = make_client(tmp_path)
    response = client.post(
        "/datasets/import",
        json={
            "name": "Conference profiles",
            "record_type": "profile",
            "filename": "profiles.csv",
            "mapping": {
                "username": "handle",
                "platform": "network",
                "display_name": "full_name",
                "bio": "description",
                "followers_count": "followers",
                "verified": "is_verified",
                "confidence": "score",
            },
            "rows": [
                {
                    "handle": "@AdaLovelace",
                    "network": "X",
                    "full_name": "Ada Lovelace",
                    "description": "Computing pioneer",
                    "followers": "1200",
                    "is_verified": "yes",
                    "score": "0.92",
                    "unmapped_note": "preserve me",
                },
                {
                    "handle": "",
                    "network": "X",
                    "full_name": "No identifier",
                },
            ],
        },
    )

    assert response.status_code == 201
    result = response.json()
    assert result["imported"] == 1
    assert result["rejected"] == 1
    assert result["rejected_rows"][0]["row_number"] == 2

    exact = client.get(
        "/datasets/search/profiles", params={"query": "adalovelace"}
    ).json()["records"]
    assert len(exact) == 1
    record = exact[0]
    assert record["username"] == "AdaLovelace"
    assert record["verified"] is True
    assert record["metrics"]["followers_count"] == 1200
    assert record["dataset_name"] == "Conference profiles"
    assert record["confidence"] == 0.92
    assert record["raw"]["unmapped_note"] == "preserve me"

    fuzzy = client.get(
        "/datasets/search/profiles",
        params={"query": "lovelac", "fuzzy": "true"},
    ).json()["records"]
    assert len(fuzzy) == 1

    datasets = client.get("/datasets").json()
    assert datasets[0]["row_count"] == 1
    assert datasets[0]["rejected_count"] == 1


def test_phone_import_search_records_and_delete(tmp_path):
    client = make_client(tmp_path)
    imported = client.post(
        "/datasets/import",
        json={
            "name": "Subscriber export",
            "record_type": "phone",
            "filename": "subscribers.jsonl",
            "mapping": {
                "phone_number": "number",
                "caller_name": "name",
                "country_code": "country",
                "carrier_name": "carrier",
                "line_type": "kind",
            },
            "rows": [
                {
                    "number": "+1 (813) 555-1212",
                    "name": "Example Subscriber",
                    "country": "US",
                    "carrier": "Example Wireless",
                    "kind": "mobile",
                },
                {"number": "not-a-number", "name": "Invalid"},
            ],
        },
    )

    assert imported.status_code == 201
    result = imported.json()
    assert result["imported"] == 1
    dataset_id = result["dataset_id"]

    matches = client.get(
        "/datasets/search/phones", params={"phone_number": "+18135551212"}
    ).json()["records"]
    assert len(matches) == 1
    assert matches[0]["phone_number"] == "+18135551212"
    assert matches[0]["caller_name"] == "Example Subscriber"
    assert matches[0]["carrier_name"] == "Example Wireless"

    records = client.get(f"/datasets/{dataset_id}/records")
    assert records.status_code == 200
    assert len(records.json()["records"]) == 1

    assert client.delete(f"/datasets/{dataset_id}").status_code == 204
    assert client.get("/datasets").json() == []
    assert (
        client.get(
            "/datasets/search/phones", params={"phone_number": "+18135551212"}
        ).json()["records"]
        == []
    )


def test_documented_sample_files_import_and_search(tmp_path):
    client = make_client(tmp_path)
    samples = ROOT / "examples" / "datasets"

    with (samples / "sample_entities.csv").open(newline="", encoding="utf-8") as file:
        entity_rows = list(csv.DictReader(file))
    entity_import = client.post(
        "/datasets/import",
        json={
            "name": "Fictional entity samples",
            "filename": "sample_entities.csv",
            "rows": entity_rows,
        },
    )
    assert entity_import.status_code == 201
    assert entity_import.json()["imported"] == 3
    assert entity_import.json()["profile_identifiers"] == 2
    assert entity_import.json()["phone_identifiers"] == 2
    combined = client.get(
        "/datasets/search/profiles", params={"query": "demo_ada_1843"}
    ).json()["records"]
    assert any(
        record.get("entity", {}).get("phone_numbers", [{}])[0].get("phone_number")
        == "+12025550101"
        for record in combined
        if record.get("entity", {}).get("phone_numbers")
    )

    with (samples / "sample_profiles.csv").open(newline="", encoding="utf-8") as file:
        profile_rows = list(csv.DictReader(file))
    profile_import = client.post(
        "/datasets/import",
        json={
            "name": "Fictional profile samples",
            "record_type": "profile",
            "filename": "sample_profiles.csv",
            "rows": profile_rows,
        },
    )
    assert profile_import.status_code == 201
    assert profile_import.json()["imported"] == 4
    assert profile_import.json()["rejected"] == 0

    profiles = client.get(
        "/datasets/search/profiles", params={"query": "demo_ada_1843"}
    ).json()["records"]
    assert len(profiles) == 2
    assert profiles[0]["name"] == "Ada Example"
    assert profiles[0]["metrics"]["followers_count"] == 12450

    with (samples / "sample_phone_records.jsonl").open(encoding="utf-8") as file:
        phone_rows = [json.loads(line) for line in file if line.strip()]
    phone_import = client.post(
        "/datasets/import",
        json={
            "name": "Fictional phone samples",
            "record_type": "phone",
            "filename": "sample_phone_records.jsonl",
            "rows": phone_rows,
        },
    )
    assert phone_import.status_code == 201
    assert phone_import.json()["imported"] == 4
    assert phone_import.json()["rejected"] == 0

    phones = client.get(
        "/datasets/search/phones", params={"phone_number": "+12025550104"}
    ).json()["records"]
    assert len(phones) == 1
    assert phones[0]["valid"] is False
    assert phones[0]["raw"]["case_note"].endswith(
        "used to exercise false and null values."
    )


def test_geospatial_import_radius_query_and_associated_phone_metadata(tmp_path):
    client = make_client(tmp_path)
    with (ROOT / "examples" / "datasets" / "geospatial_entities.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    imported = client.post(
        "/datasets/import",
        json={"name": "Synthetic geospatial entities", "record_type": "entity", "rows": rows},
    )
    assert imported.status_code == 201
    assert imported.json()["imported"] == 3

    response = client.get(
        "/datasets/search/geo",
        params={"latitude": 51.5074, "longitude": -0.1278, "radius_miles": 5},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["type"] == "FeatureCollection"
    assert len(payload["features"]) == 1
    marker = payload["features"][0]
    assert marker["geometry"]["coordinates"] == [-0.1278, 51.5074]
    assert marker["properties"]["title"] == "London Map Demo"
    assert marker["properties"]["location_accuracy"] == "exact"
    assert marker["properties"]["provenance"]["dataset_name"] == "Synthetic geospatial entities"
    assert marker["properties"]["associated_phones"][0]["phone_number"] == "+12025550111"

    filtered = client.get(
        "/datasets/search/geo",
        params={"latitude": 51.5074, "longitude": -0.1278, "radius_miles": 5, "query": "missing"},
    )
    assert filtered.json()["features"] == []


def test_invalid_coordinate_pairs_are_rejected(tmp_path):
    client = make_client(tmp_path)
    response = client.post(
        "/datasets/import",
        json={
            "name": "Invalid coordinates",
            "record_type": "entity",
            "rows": [
                {"username": "missing_longitude", "latitude": 20},
                {"username": "bad_latitude", "latitude": 95, "longitude": 0},
            ],
        },
    )
    assert response.status_code == 201
    assert response.json()["imported"] == 0
    assert response.json()["rejected"] == 2
    assert "provided together" in response.json()["rejected_rows"][0]["reason"]
    assert "between -90 and 90" in response.json()["rejected_rows"][1]["reason"]


def test_existing_database_receives_additive_geospatial_migration(tmp_path):
    database = tmp_path / "existing.db"
    legacy_schema = SCHEMA_SQL
    for column in (
        "    latitude REAL,\n",
        "    longitude REAL,\n",
        "    location_accuracy TEXT,\n",
        "    location_source TEXT,\n",
    ):
        legacy_schema = legacy_schema.replace(column, "")
    with sqlite3.connect(database) as connection:
        connection.executescript(legacy_schema)
        connection.execute(
            "INSERT INTO datasets VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("existing", "Existing dataset", "profile", None, "2026-01-01T00:00:00Z", 0, 0),
        )

    client = TestClient(create_app(database))
    assert client.get("/datasets").json()[0]["name"] == "Existing dataset"
    with sqlite3.connect(database) as connection:
        entity_columns = {row[1] for row in connection.execute("PRAGMA table_info(entities)")}
        profile_columns = {row[1] for row in connection.execute("PRAGMA table_info(profile_records)")}
    for columns in (entity_columns, profile_columns):
        assert {"latitude", "longitude", "location_accuracy", "location_source"} <= columns


def import_profiles(client, rows, name="Mixed platforms"):
    response = client.post(
        "/datasets/import",
        json={
            "name": name,
            "record_type": "profile",
            "mapping": {"username": "handle", "platform": "network", "profile_url": "url"},
            "rows": rows,
        },
    )
    assert response.status_code == 201
    return response.json()


def test_profile_platforms_are_normalized_and_filterable(tmp_path):
    client = make_client(tmp_path)
    import_profiles(client, [
        {"handle": "shared_handle", "network": "Twitter"},
        {"handle": "shared_handle", "network": "", "url": "https://www.instagram.com/shared_handle/"},
        {"handle": "shared_handle", "network": "Example Network"},
        {"handle": "", "network": "", "url": "https://mobile.twitter.com/url_only"},
        {"handle": "shared_handle", "network": "", "url": "https://unknown.example/shared_handle"},
    ])

    records = client.get(
        "/datasets/search/profiles", params={"query": "shared_handle"}
    ).json()["records"]
    assert sorted((record["platform"], record["platform_id"] or "") for record in records) == [
        ("Example Network", "example-network"),
        ("Imported", ""),
        ("Imported", "instagram"),
        ("Twitter", "x"),
    ]

    url_only = client.get("/datasets/search/profiles", params={"query": "url_only"}).json()["records"]
    assert url_only[0]["platform_id"] == "x"

    for platform, expected in (("instagram", "instagram"), ("X", "x"), ("twitter", "x")):
        response = client.get(
            "/datasets/search/profiles", params={"query": "shared_handle", "platform": platform}
        ).json()
        assert response["platform"] == expected
        assert [record["platform_id"] for record in response["records"]] == [expected]

    fuzzy = client.get(
        "/datasets/search/profiles",
        params={"query": "shared", "fuzzy": "true", "platform": "example network"},
    ).json()["records"]
    assert [record["platform"] for record in fuzzy] == ["Example Network"]

    nothing = client.get(
        "/datasets/search/profiles", params={"query": "shared_handle", "platform": "imported"}
    ).json()
    assert nothing["platform"] is None
    assert nothing["records"] == []


def test_entity_profiles_carry_platform_ids(tmp_path):
    client = make_client(tmp_path)
    response = client.post(
        "/datasets/import",
        json={
            "name": "Entities",
            "record_type": "entity",
            "mapping": {"username": "handle", "platform": "network"},
            "rows": [{"handle": "entity_handle", "network": "IG", "display_name": "Entity"}],
        },
    )
    assert response.status_code == 201
    record = client.get(
        "/datasets/search/profiles", params={"query": "entity_handle", "platform": "instagram"}
    ).json()["records"][0]
    assert record["platform"] == "IG"
    assert record["platform_id"] == "instagram"
    assert record["entity"]["profiles"][0]["platform_id"] == "instagram"


def test_existing_profiles_receive_platform_ids_on_upgrade(tmp_path):
    database = tmp_path / "existing.db"
    client = TestClient(create_app(database))
    import_profiles(client, [
        {"handle": "old_x", "network": "twitter.com"},
        {"handle": "old_ig", "network": "Imported", "url": "https://instagram.com/old_ig"},
    ])
    with sqlite3.connect(database) as connection:
        connection.execute("DROP INDEX idx_profile_platform")
        connection.execute("ALTER TABLE profile_records DROP COLUMN platform_id")

    upgraded = TestClient(create_app(database))
    for query, expected in (("old_x", "x"), ("old_ig", "instagram")):
        records = upgraded.get(
            "/datasets/search/profiles", params={"query": query, "platform": expected}
        ).json()["records"]
        assert [record["platform_id"] for record in records] == [expected]
