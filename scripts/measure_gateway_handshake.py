#!/usr/bin/env python3
"""Measure fresh TLS 1.3 handshakes against a local staging gateway."""
import argparse
import json
import math
import os
import re
import statistics
import subprocess
import time


def measure(port, certificate, group, count):
    command = [
        "openssl", "s_client", "-connect", f"127.0.0.1:{port}",
        "-tls1_3", "-groups", group, "-verifyCAfile", certificate,
        "-verify_ip", "127.0.0.1", "-verify_return_error",
        "-no_ticket", "-no_ign_eof",
    ]
    samples = []
    failures = []
    for _ in range(count):
        start = time.perf_counter_ns()
        try:
            result = subprocess.run(
                command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, timeout=5,
                env={**os.environ, "LC_ALL": "C"}, check=False,
            )
        except subprocess.TimeoutExpired:
            failures.append("OpenSSL handshake timed out")
            continue
        duration_ms = (time.perf_counter_ns() - start) / 1_000_000
        sizes = re.search(r"SSL handshake has read (\d+) bytes and written (\d+) bytes", result.stdout)
        selected = re.search(r"(?m)^(?:Negotiated TLS1\.3 group|(?:Peer|Server) Temp Key): ([^,\s]+)", result.stdout)
        verified = "Verify return code: 0 (ok)" in result.stdout
        fresh = "New, TLSv1.3," in result.stdout
        if result.returncode or not sizes or not selected or not verified or not fresh:
            error = re.search(r"(?m)^.*?:error:.*?:.*?:.*?:(.*?):", result.stdout)
            failures.append(error[1] if error else "Missing verified fresh TLS 1.3 handshake evidence")
            continue
        if selected[1].casefold() != group.casefold():
            failures.append(f"Unexpected TLS group {selected[1]}")
            continue
        samples.append((duration_ms, int(sizes[1]), int(sizes[2])))

    report = {"group": group, "attempted": count, "successful": len(samples), "failed": len(failures)}
    if samples:
        durations, received, sent = zip(*samples)
        report.update(
            median_cli_ms=round(statistics.median(durations), 3),
            p95_cli_ms=round(sorted(durations)[math.ceil(0.95 * len(durations)) - 1], 3),
            handshake_received_bytes=sorted(set(received)),
            handshake_sent_bytes=sorted(set(sent)),
        )
    if failures:
        report["errors"] = sorted(set(failures))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--certificate", required=True, help="PEM for the staging gateway certificate")
    parser.add_argument("--group", required=True, choices=("X25519", "X25519MLKEM768"))
    parser.add_argument("--count", default=30, type=int)
    parser.add_argument("--expect-rejected", action="store_true",
                        help="Require an explicit TLS handshake failure alert on every attempt")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or args.count < 1:
        parser.error("provide a valid TCP port and at least one attempt")
    report = measure(args.port, args.certificate, args.group, args.count)
    print(json.dumps(report, indent=2))
    if args.expect_rejected:
        return int(report["successful"] != 0 or any(
            "alert handshake failure" not in error.lower() for error in report.get("errors", [])
        ))
    return int(report["failed"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())
