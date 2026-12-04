# Quantum Horizon staging readiness report

The December 4, 2026 pilot used Whoisit from Platform v1.2.5 on amd64. The subsequent v1.2.6 release checks confirmed the default key exchange on fresh installations and upgrades. Project decisions are tracked in [Platform issue #32](https://github.com/osint-services/platform/issues/32).

## Transport boundaries

```mermaid
flowchart LR
    W["Whoisit desktop<br/>Electron main process"] -->|"Verified loopback TLS + desktop token"| G["Platform nginx gateway"]
    W -->|"Loopback HTTP health probes"| G
    G -->|"Private Compose HTTP"| S["Platform services"]
    S -->|"Separate outbound HTTPS connections"| P["External providers"]
    S --> D["Local SQLite volumes"]
```

| Boundary | Owner and configuration | Data and retention | Evidence |
| --- | --- | --- | --- |
| Whoisit to nginx | Whoisit Electron main uses the packaged Node HTTPS stack. It verifies the gateway's current P-256 ECDSA certificate and its loopback IP. The normal client leaves group selection at runtime defaults. | Protected routes carry a desktop bearer token and may carry lookup identifiers, dataset contents, and location data. Treat any recorded payload as sensitive. | Staging uses the read-only dataset schema request with generated credentials. See the results below. |
| Readiness and gateway to services | Platform owns the unauthenticated loopback HTTP health probes. nginx forwards requests separately over HTTP to services in its network namespace or private Compose network. | Loopback health probes carry service status. Internal HTTP may carry lookup data and the separate phone-service token. | Configuration and source inspection. The TLS session ends at nginx. |
| Services to providers | Owning services initiate independent HTTPS sessions with X, Twilio, public username sites, the default Nominatim geocoder, and crt.sh. An operator can configure a different geocoder URL. The providers operate their TLS endpoints. | Depending on the service, the payload may contain a username, phone number, search terms, coordinates, or domain. Provider retention and negotiated groups were outside this pilot. | Pinned source and configuration only. No live provider calls were part of the staging test. |
| Local storage | Platform owns the dataset SQLite database and certificate snapshots. Social Mapping and Phone Search store geocoder cache and quota state in their own volumes. | Imported records remain valuable as long as the operator retains them. Geocoder cache defaults to 30 days. Confirm actual pruning, backup retention, and restore requirements with the operator. | Compose and source inspection. See the synthetic restore test below. |

Certificate inventory captures historical CT evidence for configured domains. A record can carry the observed certificate, source, and time. The [certificate inventory contract](certificate-inventory.md) describes the source and freshness semantics that readiness reports can reuse. A negotiated-group observation needs separate active evidence from the specific connection.

## Staging procedure

1. Verify the [v1.2.5 installer](https://github.com/osint-services/platform/releases/tag/v1.2.5) against its published SHA-256 and extract it with `dpkg-deb -x`. Run the extracted x86-64 binary on a disposable Linux machine with Docker Engine 28 or newer and no existing Platform stack, release image tags, or listener on loopback port 80. Use a fresh app profile and empty provider credentials. The bundled Compose file and images live in `usr/lib/whoisit/resources/osint-platform`.
2. In the extracted package's nginx configuration, add the lines below under `http`. Leave the server's TLS settings at release defaults for the first run. The test log records only protocol, group, session reuse, status, and route path. Use only synthetic requests.
3. Start the packaged application. Its normal startup requests the dataset schema over TLS after an unauthenticated loopback request receives HTTP 401. Use `docker compose --project-name platform --env-file PATH_TO_PROFILE/platform/.env -f compose.yaml logs proxy` from the bundled asset directory to find the HTTPS request to `/datasets/schema/entity`. Record TLS protocol, group, reuse, and HTTP status. Record the pinned release and runtime versions, including `nginx -V` and the proxy's active OpenSSL version.
4. Exit Whoisit. Under the TLS server block, add `ssl_protocols TLSv1.3;` and `ssl_conf_command Groups X25519;`. Recreate the disposable stack and reopen Whoisit. Repeat with `ssl_conf_command Groups X25519MLKEM768;` for the hybrid-required case.
5. For each explicit policy, run the probe below using the currently published `443/tcp` loopback port and current certificate, which can be read from `/etc/nginx/desktop.crt` in the proxy container. For the hybrid-required case run the probe again with `--group X25519 --count 5 --expect-rejected`. A refusal or timeout fails the negative test. The test requires the TLS handshake-failure alert.
6. In a hybrid-capable client, use the previous proxy container's certificate as the only trust anchor, then test the current certificate with `-verify_ip 127.0.0.2`. Both connections should stop before sending an application request. Revert the staging directives, recreate the disposable stack without removing its volumes, and check that the packaged startup request succeeds again under the default policy.

```nginx
log_format qh 'QH protocol=$ssl_protocol group=$ssl_curve reuse=$ssl_session_reused status=$status path=$uri';
access_log /dev/stdout qh;
```

```sh
python3 scripts/measure_gateway_handshake.py --port "$PORT" --certificate "$CERT" \
  --group X25519MLKEM768 --count 30
```

## Staging results

The pilot used the published Whoisit v1.2.5 Debian artifact (SHA-256 `fbfce94467405e95a8a062befb0ebf576f021e674a02d969a1c9e9fb474d8569`). It ran Electron 45.5.0 with the bundled nginx 1.30.8 proxy, built and run with OpenSSL 3.5.9. The host was Ubuntu 26.10 x86-64 with Docker Engine 29.7.2 and Compose 2.40.3. The packaged executable ran as an unprivileged user in a disposable Xvfb test profile with the Chromium sandbox disabled for the harness. The deployment used the bundled service images, verified against the archive's manifest digests, with temporary tags and a dedicated Compose project.

| Gateway policy | Key exchange observed on the packaged request | Protocol | Result |
| --- | --- | --- | --- |
| Released TLS defaults | X25519MLKEM768 | TLS 1.3 | HTTP 200 |
| TLS 1.3, classical group only | X25519 | TLS 1.3 | HTTP 200 |
| TLS 1.3, hybrid group only | X25519MLKEM768 | TLS 1.3 | HTTP 200 |
| Rolled back to release TLS defaults | X25519MLKEM768 | TLS 1.3 | HTTP 200 |

Each packaged request above was fresh. The default gateway also accepted a client restricted to X25519 in 5 of 5 connection attempts. With hybrid required, a classical-only OpenSSL client received a handshake-failure alert in 5 of 5 attempts. Separate certificate controls rejected both the previous proxy container's certificate and an incorrect IP identity before any HTTP request.

| Explicit group | Successful / attempted | Median CLI time | p95 CLI time | Handshake bytes sent by client | Handshake bytes received by client |
| --- | ---: | ---: | ---: | ---: | ---: |
| X25519 | 30 / 30 | 9.635 ms | 10.722 ms | 296 | 792–794 |
| X25519MLKEM768 | 30 / 30 | 9.048 ms | 9.349 ms | 1,480 | 1,880–1,882 |

The benchmark used fresh OpenSSL 4.0.3 processes with verified TLS 1.3 and no session reuse. Elapsed time includes CLI startup and verification. The loopback timings cannot establish a latency advantage for either group. The hybrid handshake moved about 2.3 KB more in this fixture. A separate one-attempt OpenSSL check saved a hybrid session ticket with `-sess_out`, then used it with `-sess_in` against the same default proxy. The second connection reported `Reused, TLSv1.3` and verified the certificate. This resumption result is outside the benchmark.

The first attempt reused an unrelated local image under the expected release tag, which prevented the gateway from creating its certificate. The successful pilot used the archive's exact image manifests under disposable tags. [Whoisit installer follow-up](https://github.com/osint-services/whoisit/issues/16)

## Platform v1.2.6 release confirmation

The December 4 release workflow ran the installed Whoisit client on a fresh installation and on an upgrade from v1.2.5. Both startup schema requests returned HTTP 200 over TLS 1.3 with `X25519MLKEM768`. The release check observed the desktop-to-loopback-gateway connection. The latency and byte measurements above come from the v1.2.5 pilot. [Release workflow](https://github.com/osint-services/platform/actions/runs/47417167347) · [Installer](https://github.com/osint-services/platform/releases/tag/v1.2.6)

## Rollout decision

Defer a production hybrid-required policy. Keep loopback isolation and certificate verification in place. Any policy change needs a test against the exact packaged client and gateway images across supported Debian and Ubuntu versions, plus a documented exception policy for clients without a common group. Monitor negotiated group, handshake failures, and readiness in a synthetic staging lane. Before rollback, preserve the previous package and verify that it can read the existing volumes. If readiness fails after a change, restore the previous TLS policy, recreate the proxy and dependent services without deleting volumes, then repeat the certificate and readiness checks.

## Release artifact signing

The Debian release workflow publishes a SHA-256 checksum alongside the package. It detects corruption when the checksum is trusted. The supported install path uses a downloaded local package and has no detached post-quantum signature verification step.

With OpenSSL 4.0.3, disposable ML-DSA-65 and SLH-DSA-SHA2-128s keys both signed a synthetic release manifest consisting of the package digest. The signatures were 3,309 and 7,856 bytes respectively. Each verified using its own public key and rejected an altered manifest and a mismatched public key. The test exercises detached verification, independent of how apt handles repository metadata. ML-DSA is lattice-based and SLH-DSA is hash-based. These parameter sets have different security categories, so the size comparison applies only to the tested configurations. [NIST signature standards](https://csrc.nist.gov/projects/digital-signatures)

Platform release engineering owns the next decision. Test signature verification on the oldest supported installer environment before requiring it. Use a versioned manifest identifying the package, release, architecture, checksum, algorithm, and key ID. Test distribution of pinned verification keys through a trusted channel, overlapping signatures during key rotation, replacement after key compromise, and continued verification of historical releases. Keep existing release verification while establishing the new trust path. [Signing evaluation](https://github.com/osint-services/whoisit/issues/15)

## Stored data and recovery

The dataset database, certificate snapshots, geocoder cache, and quota volumes use SQLite. Compose mounts them as writable volumes and the application configuration does not specify database encryption. Host disk encryption, snapshots, off-host backups, and any public-key wrapping used to protect their keys are operator-specific and require independent verification. The settings file includes service credentials and needs its own retention and restore policy.

A synthetic restore trial used SQLite's online backup API and GnuPG AES-256 symmetric encryption with generated temporary passphrases. Both generations restored byte-for-byte, the rotated archive rejected the old passphrase, and the restored database passed its integrity check and returned the expected record. This trial uses no public-key wrapping. It did not access deployed records or prove production recovery.

Before relying on a backup, the data owner should record its confidentiality lifetime, retention and recovery objectives, key custody, rotation impact on old archives, and any asymmetric wrapping or service dependencies. Test restore into a separate location, verify application-level reads and access permissions, and retain an old key only as long as its retained backup generation needs it. [Data and recovery follow-up](https://github.com/osint-services/platform/issues/36)

## Readiness report prototype

This example uses synthetic Platform test evidence from December 4, 2026. A future report should keep the evidence source and observation date on each record so readers can tell which environment a result covers.

| Component | Supported or configured | Observed | Remaining uncertainty | Owner and next action |
| --- | --- | --- | --- | --- |
| Whoisit to nginx | The packaged client uses the gateway's runtime defaults for TLS. The hybrid group combines X25519 with ML-KEM-768, specified in [FIPS 203](https://csrc.nist.gov/pubs/fips/203/final). | v1.2.6 fresh install and upgrade both negotiated `X25519MLKEM768` over TLS 1.3 and returned HTTP 200. [Release workflow](https://github.com/osint-services/platform/actions/runs/47417167347) | Compatibility under a hybrid-only policy across supported Linux environments. | Whoisit and Platform maintainers. Test compatibility before changing policy. |
| Gateway certificate | The packaged client verifies the proxy's P-256 ECDSA certificate and loopback address. | The pilot rejected a certificate from a previous container and an incorrect IP identity. [Staging results](#staging-results) | A future certificate signing migration has its own compatibility needs. | Platform maintainers. Track certificate authentication independently of key exchange. |
| Provider connections | Services open separate connections to their providers. | The pilot inspected configuration and used no live provider calls. [Transport boundaries](#transport-boundaries) | The providers' negotiated groups and retention behavior. | Service maintainers. Verify provider requirements before making claims about those connections. |
| Package signing | Candidate detached ML-DSA and SLH-DSA verification was tested with OpenSSL. | The released installer has a SHA-256 checksum. A synthetic manifest was signed and checked separately. [Signing trial](#release-artifact-signing) | Verifier coverage on supported distributions, key distribution, and rotation. | Platform release maintainers. Validate the trust path before requiring detached verification. |
| Stored data | Volume retention and backup keys depend on host and operator policy. | A synthetic SQLite backup restored after a key rotation trial. [Restore trial](#stored-data-and-recovery) | Deployed key custody, retention, and recovery time. | Deployment operator. Record the policy and exercise a restore. |

### Operator walkthrough

Use the report to decide what you can say about a fresh Whoisit installation.

- Write down which connection used hybrid TLS and give the evidence source. The release workflow records the desktop-to-local-gateway connection. CT records can supply certificate provenance and dates, while the negotiated group comes from the connection itself.
- Identify one claim you would hold until you have more evidence. The report leaves upstream TLS negotiation, deployed backup recovery, and detached signing adoption unresolved.
- Identify the next action and owner for the concern you picked. For example, Platform and Whoisit maintainers own the compatibility check before changing the gateway's default requirement.

The internal walkthrough found that the first version made readers look across several sections to distinguish the release result from the benchmark. The prototype now includes direct evidence links and a separate uncertainty column. Use it for internal planning and defer standalone development pending operator feedback. [Operator review](https://github.com/osint-services/platform/issues/37)
