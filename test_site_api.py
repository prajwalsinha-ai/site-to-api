"""Tests for site-to-api."""

import ast
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from har import load_har, find_endpoints, redact_headers
from generator import generate_client

SAMPLE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      "examples", "sample.har")


def test_finds_only_api_endpoints():
    endpoints = find_endpoints(load_har(SAMPLE))
    paths = {(e["method"], e["path_template"]) for e in endpoints}
    assert paths == {("GET", "/api/products"),
                     ("GET", "/api/products/{id}"),
                     ("POST", "/api/cart/items")}


def test_query_keys_and_shapes():
    endpoints = find_endpoints(load_har(SAMPLE))
    products = next(e for e in endpoints
                    if e["path_template"] == "/api/products")
    assert products["query_keys"] == ["category", "page"]
    assert "total: number" in products["response_shape"]
    assert products["calls"] == 2


def test_secrets_never_reach_client():
    endpoints = find_endpoints(load_har(SAMPLE))
    code = generate_client(endpoints)
    assert "SECRETTOKEN123" not in code
    assert "SECRETCOOKIE" not in code
    headers = redact_headers(
        [{"name": "Authorization", "value": "Bearer abc"},
         {"name": "Accept", "value": "application/json"}])
    assert "abc" not in json.dumps(headers)


def test_generated_client_parses_and_names_methods():
    endpoints = find_endpoints(load_har(SAMPLE))
    code = generate_client(endpoints)
    ast.parse(code)
    assert "def get_products(self, **query)" in code
    assert "def get_products_by_id(self, id)" in code
    assert "def create_cart_items(self, body=None)" in code


def test_generated_client_actually_calls(tmp_path):
    # Execute the generated client against a fake transport by
    # monkeypatching urlopen through a local stub module.
    endpoints = find_endpoints(load_har(SAMPLE))
    code = generate_client(endpoints)
    namespace = {}
    exec(code, namespace)
    client = namespace["SiteClient"](
        base_url="https://shop.example.com")
    seen = {}

    class FakeResponse:
        def read(self):
            return json.dumps({"ok": True}).encode()
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False

    import urllib.request
    original = urllib.request.urlopen

    def fake_urlopen(request):
        seen["url"] = request.full_url
        seen["method"] = request.get_method()
        return FakeResponse()

    urllib.request.urlopen = fake_urlopen
    try:
        assert client.get_products_by_id(123) == {"ok": True}
    finally:
        urllib.request.urlopen = original
    assert seen["url"] == "https://shop.example.com/api/products/123"
    assert seen["method"] == "GET"


def test_empty_har(tmp_path):
    path = tmp_path / "empty.har"
    path.write_text(json.dumps({"log": {"entries": []}}))
    assert find_endpoints(load_har(str(path))) == []
