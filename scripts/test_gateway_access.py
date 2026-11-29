"""Run against an isolated Compose project with a synthetic dataset."""
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from desktop_http import desktop_open


def main():
    base = "http://127.0.0.1"
    body = json.dumps({"name": "Authorization check", "record_type": "entity",
                       "rows": [{"username": "synthetic"}]}).encode()
    create = Request(base + "/datasets/import", data=body, headers={"Content-Type": "application/json"})
    with desktop_open(create) as response:
        assert response.status == 201
        dataset_id = json.load(response)["dataset_id"]
    path = f"/datasets/{dataset_id}"
    try:
        for method, route in [("GET", "/datasets"), ("GET", path + "/records"), ("DELETE", path),
                              ("POST", "/datasets/import"), ("GET", "/map/search"),
                              ("GET", "/search/tweets"), ("GET", "/phone_search")]:
            for headers in [{}, {"Authorization": "Bearer unrelated-client"}]:
                try:
                    urlopen(Request(base + route, method=method, headers=headers), timeout=5).close()
                except HTTPError as error:
                    assert error.code == 401, (method, route, error.code)
                else:
                    raise AssertionError((method, route, "accepted unrelated client"))
        with desktop_open(base + path + "/records") as response:
            assert response.status == 200
    finally:
        with desktop_open(Request(base + path, method="DELETE")) as response:
            assert response.status == 204


if __name__ == "__main__":
    main()
