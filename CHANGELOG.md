# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

- Gate the Whoisit dependency audit in the installer workflow on an allowlist with reasons and expiry dates. It allows four high advisories in build tooling that have no fix yet until 2027-03-31 and fails on any other high or critical advisory.
- Update `tar` and `ws` in Whoisit's build tooling and `parse5` in the Social Mapping client's test tooling to patched versions.
## [1.2.7]

- Look up profiles through the [social profile provider contract](https://github.com/osint-services/profile_search/blob/main/docs/provider-contract.md). X lookups keep their fields and add `platform` and `profile_url`.
- Add optional Instagram lookups for public business and creator accounts through Instagram Graph API business discovery. Set `INSTAGRAM_ACCESS_TOKEN` and `INSTAGRAM_BUSINESS_ACCOUNT_ID` in `.env` or from Whoisit Integrations. Without them, everything else works as before.
- Set the optional `INSTAGRAM_APP_SECRET`, in `.env` or from Whoisit Integrations, to sign Instagram requests with `appsecret_proof`. It is required if the Meta app has "Require App Secret" turned on.
- Whoisit shows each profile's own platform, offers **Inspect profile** only for sites a configured provider serves, filters profile searches by platform, and reports each profile provider in Integrations.
- Whoisit names imported profiles without a platform label after their platform instead of "Imported", shows the X API credits note only on X results, and lines up panel grids that were shifted right on every page.
- Behavior changes:
  - `/focus` returns 400 for URLs on sites without a provider. Before, it looked the username up on X.
  - `/focus` returns 404 for an X username that does not exist. Before, it returned an empty object.
  - `/focus/readyz` reports each provider's status and hosts, and returns 200 while at least one provider is configured.
- Update glibc (`libc6`, `libc-bin`) in the Debian backend images for CVE-2026-136270.
- Normalize imported profile platforms to stable platform ids, such as `x` for `Twitter` or a `twitter.com` URL, and filter dataset profile searches by platform. Existing profile records receive platform ids on upgrade, and the imported platform label is kept.

## [1.2.6]

- Document the [Quantum Horizon pilot](docs/quantum-horizon.md) and verify hybrid TLS 1.3 from the packaged desktop app to the local gateway during installer checks.
- Verify bundled image identities before starting Compose, and reload the trusted package images when a local release tag points at another build.
- Update OpenSSL in the Debian backends and Alpine gateway, update the gateway's BusyBox packages, and Whoisit build dependencies. Keep FastAPI compatible with OpenTelemetry.
- Test an in-place upgrade from 1.2.5 with the existing datasets, settings, and geocoder cache.

## [1.2.5]

- Authenticate Whoisit data requests, including dataset imports, reads, deletes, and dataset-backed map searches.
- Give the phone lookup service a separate credential and persist its rate and spending reservations across restarts.
- Verify that upgrading from 1.2.4 preserves imported datasets, desktop settings, and the geocoder cache.

## [1.2.4]

- Audit the desktop and standalone client lockfiles and scan the six bundled container images before publishing.
- Attach dependency audit reports to installer CI and verify an in-place upgrade from v1.2.3.

## [1.2.3]

- Apply Debian and Alpine security updates to the bundled backend and gateway images.
- Remove pip and its vendored code from the backend runtime images after installing service dependencies.
- Update the bundled component pins and verify an in-place upgrade from v1.2.2.

## [1.2.2]

- Reject unsupported map sources before contacting the geocoder.
- Document Docker socket permissions and how to launch Whoisit with refreshed group membership.
- Verify upgrades from the previous unified installer, including preservation of datasets, settings, and the geocoder cache.

## [1.2.1]

- Updated Electron and Electron Forge, enabled renderer sandboxing, and opened external web links in the default browser.
- Required Docker Engine 28 or newer for desktop-managed and source-script startup, with support for Compose v2 and v5.
- Allowed dataset import requests up to 16 MiB and restored query parameters on the deprecated map route.
- Updated the Python base image and backend dependencies. Profile Search and Social Mapping now call X API v2 directly, removing Tweepy and OAuthlib while retaining the existing bearer-token settings.
- Ran installer checks on gateway, dependency, and packaging changes and exercised both supported Compose versions.

## [1.2.0]

- Added a single Debian/Ubuntu amd64 installer for Whoisit and the platform backend.
- Started the bundled Compose stack from Whoisit and showed service readiness in the desktop UI.
- Kept desktop settings per user and reused the platform dataset and geocoder volumes during upgrades.
- Kept the phone service available when Twilio credentials are unset.

## [1.1.0]

### Added
- Added passive certificate inventory for configured domains with persistent snapshots and a desktop Certificates workspace.
- Integrated `social_mapping` as a pinned submodule and Compose service with `/map/*` nginx routing, readiness checks, and persistent geocoder cache storage.
- Added explicit geospatial dataset fields, additive migration, radius search, GeoJSON provenance, and associated phone metadata.
- Added synthetic London, Arlington, and Portland entities plus credential-free import and end-to-end helper scripts.
- Added a platform CI path that validates tests, Compose configuration, and the complete synthetic London map flow.
- Added search-result **Go to map** handoffs for records with explicit coordinates, including safe phone-to-associated-entity navigation.

### Changed
- Bound the default desktop gateway to IPv4 loopback.
- Routed the native whoisit Map workspace and standalone Social Mapping client through the same canonical `/map/search` API.
- Coordinate handoffs now bypass text geocoding, center the Map workspace on the evidence, and select the matching record when available.
- Switched public submodule URLs to HTTPS so recursive clones do not require organization SSH keys.

## 2026-07-17

### Added

- Sparse entities that can contain a profile identifier, a phone identifier, or both, with associations visible from either search.
- Persistent SQLite-backed profile and phone datasets with mapped imports and local search.
- CSV, JSON, JSONL, and NDJSON parsing with automatic field suggestions and previews.
- Per-row validation, rejected-row reporting, provenance, observation time, confidence, and raw source retention.
- Search history and combined live/local results in the Electron application.
- Integration status and credential management for X/Tweepy and Twilio Lookup.
- Rich username result cards that remain informative when paid X profile inspection is unavailable.
- Fictional sample profile and phone files for testing the dataset workflow without real personal data.
- Regression coverage for dataset imports and deletion, fuzzy profile and normalized phone search, health endpoints, and renderer parsers.

### Changed

- Replaced the desktop record-type selector with one entity ingestion and field-mapping pipeline.
- Added an in-place SQLite schema migration while retaining legacy profile and phone import compatibility.
- Unified username and phone lookup into a Search workspace with Auto, Profile, and Phone modes plus source filters that avoid unnecessary provider calls.
- Reorganized the desktop application into Search, Datasets, Integrations, and History workspaces.
- Expanded profile and caller details with provider metadata, provenance, freshness, confidence, metrics, and raw JSON inspection.
- Increased the desktop window size and stopped opening DevTools in normal runs.
- Kept API failures scoped to their own source and search workflow.
- Added dataset routing, persistence, and readiness checks to the deployed architecture.
- Restricted saved provider credentials to the operating-system user and prevented existing secrets from being returned to the UI.
- Fixed platform-root discovery in packaged Electron layouts so integration settings use the correct `.env` file.
- Mapped X API failures to explicit profile-inspection responses, including `402` for depleted credits and `429` for rate limits.
- Made nginx resolve Compose service names at request time, preventing cross-service 404s after containers receive new IP addresses.

### Documentation

- Rewrote the root architecture and setup guide.
- Expanded environment-variable guidance.
- Rewrote the desktop UI guide and added a dataset service guide.
- Updated the OSINT Services organization profile README.

## 2026-07-16

### Added
- Added `/healthz` endpoints to the profile checker, profile search, and phone lookup services.
- Added a smoke test covering the health endpoints for the platform services.

### Changed
- Parallelized the username scan flow in the profile checker with a bounded semaphore to reduce overall request latency.
- Removed the obsolete `version` field from the Compose file and kept the deployment configuration in sync with newer Docker Compose behavior.

### Documentation
- Expanded the root README with notes about health checks and the recent hardening work.
