#!/usr/bin/env python3
import json
import sys
from urllib import parse

from desktop_http import desktop_open
from import_geospatial_demo import import_demo


def main() -> int:
    base_url = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost").rstrip("/")
    dataset_id = import_demo(base_url)["dataset_id"]
    query = parse.urlencode(
        {"latitude": 51.5074, "longitude": -0.1278, "radius_miles": 5, "sources": "datasets"}
    )
    with desktop_open(f"{base_url}/map/search?{query}", timeout=20) as response:
        payload = json.load(response)
    matches = [
        feature for feature in payload["features"]
        if feature["properties"]["title"] == "London Map Demo"
        and feature["properties"]["provenance"]["dataset_id"] == dataset_id
    ]
    if len(matches) != 1:
        raise RuntimeError("London synthetic marker was not returned")
    properties = matches[0]["properties"]
    if properties["source"] != "datasets" or properties["location_accuracy"] != "exact":
        raise RuntimeError("London marker is missing source or accuracy metadata")
    if not properties["associated_phones"]:
        raise RuntimeError("Associated phone metadata was not returned")
    print("Social Mapping end-to-end check passed with the synthetic London marker.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
