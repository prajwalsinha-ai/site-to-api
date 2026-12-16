"""Read a HAR capture and find the API calls worth keeping.

A HAR file is the standard recording of browser network traffic:
every request and response, headers and bodies included. That
last part matters. HAR files contain cookies, auth tokens and
session ids, so anything derived from one must redact secrets
before it is written to disk or shown to a model.

This module keeps JSON API calls, drops assets and trackers,
groups repeated calls to the same endpoint, and infers which
parts of the URL vary between calls. Those varying parts become
the parameters of the generated client.
"""

import json
import re
from urllib.parse import urlparse, parse_qsl

ASSET_EXTENSIONS = (".js", ".css", ".png", ".jpg", ".jpeg", ".gif",
                    ".svg", ".webp", ".ico", ".woff", ".woff2",
                    ".ttf", ".map", ".mp4", ".webm")
TRACKER_HINTS = ("google-analytics", "googletagmanager",
                 "doubleclick", "facebook.com/tr", "hotjar",
                 "segment.io", "mixpanel", "amplitude",
                 "sentry.io", "clarity.ms")

SECRET_HEADERS = {"authorization", "cookie", "x-api-key",
                  "x-auth-token", "x-csrf-token", "x-xsrf-token"}
SECRET_PARAMS = {"key", "api_key", "apikey", "access_token",
                 "token", "secret", "password", "auth", "sig",
                 "signature"}


def load_har(path):
    with open(path, encoding="utf-8") as f:
        har = json.load(f)
    return har.get("log", {}).get("entries", [])


def _is_api_call(entry):
    request = entry.get("request", {})
    response = entry.get("response", {})
    url = request.get("url", "")
    if urlparse(url).path.lower().endswith(ASSET_EXTENSIONS):
        return False
    if any(hint in url for hint in TRACKER_HINTS):
        return False
    content_type = ""
    for header in response.get("headers", []):
        if header.get("name", "").lower() == "content-type":
            content_type = header.get("value", "").lower()
    if "json" in content_type:
        return True
    body = response.get("content", {}).get("text", "")
    return body.lstrip().startswith(("{", "["))


def _shape(value, depth=0):
    """Describe a JSON value's shape, for client docstrings."""
    if depth > 3:
        return "..."
    if isinstance(value, dict):
        inner = ", ".join("%s: %s" % (k, _shape(v, depth + 1))
                          for k, v in list(value.items())[:8])
        return "{%s}" % inner
    if isinstance(value, list):
        return "[%s]" % (_shape(value[0], depth + 1) if value
                          else "empty")
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "str"
    return "null"


def redact_headers(headers):
    """Keep header names, replace secret values. Names are useful
    for a client; values are credentials."""
    out = {}
    for header in headers:
        name = header.get("name", "")
        if name.lower() in SECRET_HEADERS:
            out[name] = "[redacted: set your own]"
        elif name.lower() not in ("host", "content-length",
                                  "connection", "accept-encoding"):
            out[name] = header.get("value", "")
    return out


def _template_path(paths):
    """Turn /api/items/123 and /api/items/456 into /api/items/{id}."""
    split = [p.strip("/").split("/") for p in paths]
    if len({len(s) for s in split}) != 1:
        return paths[0], []
    params = []
    parts = []
    for i, segment in enumerate(split[0]):
        values = {s[i] for s in split}
        if len(values) > 1 or re.fullmatch(r"\d+|[0-9a-f-]{16,}",
                                           segment):
            name = "id" if not params else "id%d" % (len(params) + 1)
            params.append(name)
            parts.append("{%s}" % name)
        else:
            parts.append(segment)
    return "/" + "/".join(parts), params


def find_endpoints(entries):
    """Group API calls into endpoints with inferred parameters."""
    groups = {}
    for entry in entries:
        if not _is_api_call(entry):
            continue
        request = entry["request"]
        parsed = urlparse(request["url"])
        method = request.get("method", "GET").upper()
        # Group by method, host and path with ids normalised.
        normalised = re.sub(r"/(\d+|[0-9a-f-]{16,})(?=/|$)",
                            "/{id}", parsed.path)
        key = (method, parsed.netloc, normalised)
        group = groups.setdefault(key, {
            "method": method, "host": parsed.netloc,
            "scheme": parsed.scheme or "https",
            "paths": [], "query_keys": set(), "query_example": {},
            "headers": {}, "statuses": set(), "response_shape": "",
            "calls": 0, "request_body_shape": "",
        })
        group["paths"].append(parsed.path)
        group["calls"] += 1
        group["statuses"].add(entry["response"].get("status", 0))
        for name, value in parse_qsl(parsed.query):
            group["query_keys"].add(name)
            if name.lower() in SECRET_PARAMS:
                group["query_example"][name] = "[redacted]"
            else:
                group["query_example"].setdefault(name, value)
        group["headers"] = redact_headers(request.get("headers", []))
        body = entry["response"].get("content", {}).get("text", "")
        try:
            group["response_shape"] = _shape(json.loads(body))
        except (json.JSONDecodeError, ValueError):
            pass
        post = request.get("postData", {}).get("text", "")
        if post:
            try:
                group["request_body_shape"] = _shape(json.loads(post))
            except (json.JSONDecodeError, ValueError):
                group["request_body_shape"] = "raw text"
    endpoints = []
    for group in groups.values():
        template, params = _template_path(group.pop("paths"))
        group["path_template"] = template
        group["path_params"] = params
        group["query_keys"] = sorted(group["query_keys"])
        group["statuses"] = sorted(group["statuses"])
        endpoints.append(group)
    endpoints.sort(key=lambda e: (-e["calls"], e["path_template"]))
    return endpoints
