"""Loopback-only client for the development and installer smoke checks."""
import os
from pathlib import Path
from urllib import parse, request


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def desktop_open(req, timeout=20):
    if isinstance(req, str):
        req = request.Request(req)
    url = parse.urlsplit(req.full_url)
    if url.scheme != "http" or url.hostname not in {"localhost", "127.0.0.1", "::1"} or url.username:
        raise ValueError("Expected a local platform URL")
    token = os.getenv("DESKTOP_API_TOKEN")
    if not token:
        settings = Path(__file__).resolve().parents[1] / ".env"
        if settings.exists():
            for line in settings.read_text().splitlines():
                if line.startswith("DESKTOP_API_TOKEN="):
                    token = line.partition("=")[2].strip().strip("\"'")
    if token:
        req.add_unredirected_header("Authorization", "Bearer " + token)
    opener = request.build_opener(request.ProxyHandler({}), NoRedirect())
    return opener.open(req, timeout=timeout)
