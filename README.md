# OSINT Services Platform

The platform combines public-data services, user-supplied datasets, and evidence-oriented mapping behind one nginx endpoint and the [`whoisit`](https://github.com/osint-services/whoisit) desktop workspace.

## Install the current release

Download the unified Debian or Ubuntu x86-64 package from [Platform releases](https://github.com/osint-services/platform/releases/latest). It includes Whoisit and the prebuilt backend. Follow the [installer guide](docs/debian-installer.md) for prerequisites, first launch, certificate inventory settings, and upgrades.

## Architecture

```text
whoisit desktop app and standalone Social Mapping client
                            |
                            v
                         nginx :80
  |-- /scan/*          -> profile_checker  (public username availability)
  |-- /focus*          -> profile_search   (X and Instagram profile metadata)
  |-- /phone_search*   -> phone_search     (caller-name data)
  |-- /datasets*       -> dataset_service  (SQLite imports and geo search)
  `-- /map/*           -> social_mapping   (GeoJSON aggregation, X posts, origin geocoding)
```

Docker Compose runs the five FastAPI services, nginx, a persistent `dataset_data` volume, and a separate durable `social_mapping_cache` volume. The map service queries datasets internally and can use the same X bearer-token configuration as profile search. `whoisit` calls `/map/search` natively; it does not embed the standalone client. Search results backed by explicit coordinates include a **Go to map** action that opens the shared Map workspace at the evidence location.

Phone results can use this handoff only through an explicitly geolocated associated entity. Free-text locations and phone metadata never create a map destination.

## Desktop network access

Compose publishes nginx on `127.0.0.1:80`. Whoisit gets the running proxy’s self-signed certificate and dynamically assigned loopback TLS port from local Docker. Its main process verifies that certificate on every credentialed connection. The gateway requires a desktop bearer token on application routes, including both map search paths. Exact health and readiness routes remain available for startup probes. The dataset, map, and phone servers listen only inside the proxy's network namespace.

On first launch, Whoisit or `scripts/start.sh` generates separate desktop and phone service tokens and saves them in the owner's mode-600 Compose settings file. The gateway substitutes the service token only for an authenticated caller-name lookup and strips the desktop header on other upstream requests. The desktop token grants access to the installation's full dataset collection. Processes with access to that user's settings or Docker daemon are trusted.

For a custom local client, send `Authorization: Bearer <DESKTOP_API_TOKEN>` to the loopback gateway. The standalone browser map requires an authenticated backend adapter to use this gateway. Keep operator tokens out of browser builds. For raw Compose startup, provision two distinct random tokens first (for example, generate each with `openssl rand -hex 32`).

## Desktop certificate inventory

Open **Certificates** in the pinned desktop app. Select a configured domain and refresh its snapshot. Each historical observation shows its source, wildcard status, validity, log and retrieval times. Paste known DNS names for an exact comparison within the current view. An empty success replaces the snapshot; a failed refresh retains the previous successful observations and displays a warning. See the [inventory contract and setup](docs/certificate-inventory.md#using-the-inventory) for domain configuration and API behavior.

The release checks use synthetic data. Passing them verifies the pinned desktop build, gateway routes and snapshot behavior; it does not establish live crt.sh coverage or availability.

## Development setup

- Docker Engine 28 or newer with Compose v2 or v5
- Node.js 22.17 or newer to build the current desktop UI
- Optional X bearer token for profile inspection and X map posts
- Optional Twilio credentials for live phone lookup

```bash
git submodule update --init --recursive
cp .env.example .env
./scripts/start.sh
```

Run the desktop UI from another terminal:

```bash
cd whoisit
npm install
npm start
```

The imported-dataset map works without live credentials. Load the synthetic fixture and verify London end to end:

```bash
python3 scripts/import_geospatial_demo.py
python3 scripts/test_social_mapping_e2e.py
```

## Environment values

| Variable | Required | Used by | Meaning |
| --- | --- | --- | --- |
| `DESKTOP_API_TOKEN` | Generated | Whoisit, proxy | Authorizes desktop API operations |
| `PHONE_SEARCH_API_TOKEN` | Generated | proxy, phone_search | Authenticates the gateway to the caller-name service |
| `PHONE_SEARCH_LOOKUP_COST_MICRO_USD` | For live lookup | phone_search | Upper bound for one attempt, based on account pricing |
| `PHONE_SEARCH_DAILY_BUDGET_MICRO_USD` | For live lookup | phone_search | UTC daily spending cap in millionths of a dollar |
| `PHONE_SEARCH_REQUESTS_PER_MINUTE` | No | phone_search | Rolling request limit, defaults to 10. Reservations persist in the phone quota volume |
| `TWEEPY_BEARER_TOKEN` | No | `profile_search`, `social_mapping` | X API v2 bearer token; map searches degrade to datasets when absent |
| `INSTAGRAM_ACCESS_TOKEN` | No | `profile_search` | Access token for your own Instagram professional account, used for Instagram Graph API business discovery |
| `INSTAGRAM_BUSINESS_ACCOUNT_ID` | No | `profile_search` | Numeric ID of that professional account; Instagram lookups need both values |
| `INSTAGRAM_GRAPH_API_VERSION` | No | `profile_search` | Graph API version for Instagram lookups; defaults to `v23.0` |
| `INSTAGRAM_APP_SECRET` | No | `profile_search` | Secret of the Meta app that issued the token. When set, Instagram requests carry `appsecret_proof`; required if the app has "Require App Secret" turned on |
| `TWILIO_ACCOUNT_SID` | No | `phone_search` | Twilio account identifier |
| `TWILIO_AUTH_TOKEN` | No | `phone_search` | Twilio API secret |
| `DATASET_DB_PATH` | No | `dataset_service` | Compose uses `/data/datasets.db` in persistent storage |
| `NOMINATIM_BASE_URL` | No | `social_mapping` | Server-side search-origin geocoder |
| `NOMINATIM_USER_AGENT` | Recommended | `social_mapping` | Identifying User-Agent and contact/project URL |
| `GEOCODER_CACHE_DAYS` | No | `social_mapping` | Durable normalized place-cache refresh interval; default 30 |
| `GEOCODER_MIN_INTERVAL_SECONDS` | No | `social_mapping` | Process-wide Nominatim request spacing; default 1 |

Do not commit `.env`. Imported datasets may contain sensitive or licensed information; import only data you are authorized to retain and use.

## API routes

| Route | Purpose |
| --- | --- |
| `GET /scan/{username}` | Check supported sites for a public username |
| `GET /focus?url=...` | Retrieve a normalized public profile from the provider that serves the URL: X, or Instagram professional accounts |
| `GET /focus/readyz` | Report each profile provider's configuration and hosts |
| `GET /phone_search?phone_number=...` | Retrieve live caller-name metadata |
| `GET /datasets` | List imported datasets |
| `POST /datasets/import` | Import sparse entities, profiles, or phone records |
| `GET /datasets/search/profiles?query=...&platform=...` | Search imported profiles by username, optionally on one platform |
| `GET /datasets/search/geo` | Radius-search only records with explicit coordinate pairs |
| `GET /map/search` | Return combined GeoJSON for a place or coordinate origin |
| `GET /map/healthz` | Map process liveness |
| `GET /map/readyz` | Map cache and configuration readiness |

Dataset imports accept nullable `latitude`, `longitude`, `location_accuracy`, and `location_source` fields. Latitude and longitude must be supplied as a valid pair. The migration is additive for existing SQLite databases. Free-text record locations are not geocoded into evidence coordinates. Associated phone records can appear in marker details but never produce or imply phone/device locations.

Imported profiles keep their `platform` label as imported and gain a `platform_id`. Known platforms map to the ids that live profile lookups use, such as `x` for `X`, `Twitter` or a `twitter.com` profile URL, and `instagram` for `IG` or an `instagram.com` URL. When the label is empty or unknown, a known profile URL host decides. Other labels become a lowercase slug, such as `example-network`, and rows with neither have no id. The `platform` filter on profile search accepts an id or a known name. Existing databases receive platform ids on upgrade.

Profile lookups follow the [social profile provider contract](https://github.com/osint-services/profile_search/blob/main/docs/provider-contract.md). Every provider returns the same record with a `platform` id and canonical `profile_url`, and those ids match the dataset `platform_id` values. Instagram is optional and covers only business and creator accounts; see the [Instagram provider](https://github.com/osint-services/profile_search/blob/main/docs/instagram-provider.md). URLs on sites without a provider return 400, a provider without credentials returns 503, and `/focus/readyz` returns 200 while at least one provider is configured.

`/search/tweets?city=&distance=` remains a deprecated compatibility alias until the next major Social Mapping release.

## Operations and tests

```bash
./scripts/build.sh
./scripts/logs.sh
./scripts/stop.sh
.venv/bin/pytest -q tests
docker compose config --quiet
```

CI mocks external X and Nominatim behavior, runs platform tests, validates Compose, and starts the dataset/map/proxy path for a credential-free synthetic London test. Live X testing is optional and deliberately separate so routine CI never spends X credits.

## Documentation

- [Social Mapping](social_mapping/README.md)
- [Desktop UI guide](whoisit/README.md)
- [Dataset service guide](dataset_service/README.md)
- [Synthetic geospatial fixture](examples/datasets/geospatial_entities.csv)
- [Changelog](CHANGELOG.md)
