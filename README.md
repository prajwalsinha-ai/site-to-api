# site-to-api

Turn a website into a Python API client, from its own network traffic. No LLM, no API key, secrets redacted.

Every modern website loads its data from JSON endpoints behind the page. Scraping the rendered HTML is the fragile way to get that data; calling the endpoints the site itself uses is the stable way. Tools that do this usually send your captured traffic to a model and have it write the client. That works, but it costs API credits, it can hallucinate parameters, and the capture it reads contains your cookies and auth tokens.

This does it deterministically. Capture the traffic, filter the JSON API calls, infer which URL parts vary, and generate a clean standard-library client. Same capture, same client, every time, free to run.

```bash
pip install playwright && playwright install chromium

python site_api.py capture https://shop.example.com --out capture.har
python site_api.py inspect capture.har
# 3 API endpoint(s) found
#
# GET https://shop.example.com/api/products  (x2, status [200])
#   query: category, page
#   returns: {products: [{id: number, name: str, price: number}], total: number}
#
# GET https://shop.example.com/api/products/{id}  (x2, status [200])
#   returns: {id: number, name: str, price: number, stock: number}

python site_api.py generate capture.har --out client.py
```

```python
from client import SiteClient

client = SiteClient(headers={"Authorization": "Bearer your-token"})
client.get_products(category="shoes", page=1)
client.get_products_by_id(123)
```

Try it without capturing anything: examples/sample.har is a small synthetic capture, and inspect and generate work on it directly.

## How it works

Capture drives Chromium with Playwright and records a HAR file, the standard network-traffic format. Use --headed and click around when the data you want loads on interaction rather than page load.

Inspect and generate read the HAR, keep JSON API calls, drop assets and trackers, group repeated calls to the same endpoint, and turn varying path segments into parameters: /api/products/123 and /api/products/456 become get_products_by_id(id). Query keys, request body shape and response shape come from what the site actually returned, and land in the generated docstrings.

## The safety part

HAR files contain cookies, auth tokens and session ids. Anything derived from one must not carry them. Generated clients never contain credential values from the capture; headers are parameters you supply. Secret-looking query parameters are redacted in inspection output. There is a test that plants secrets in the sample capture and asserts they never reach the client.

The raw HAR still holds your secrets. Treat it like a password file: never commit it, never send it to a model, delete it when done. The .gitignore here blocks .har files for exactly that reason.

## Honest limits

Private endpoints are not a public API. They change without notice, they may require signing or session state this client does not reproduce, and sites with aggressive bot detection may block capture or the client. Only automate sites whose terms allow it, with your own account and data you may use.

Generation covers the common shape: JSON in, JSON out, path and query parameters. GraphQL, websockets, protobuf and signed requests need hand work on top of the generated starting point. If an endpoint is missing from the output, the capture never triggered it.

## Files

- site_api.py: capture, inspect and generate commands
- har.py: HAR parsing, endpoint discovery, secret redaction
- generator.py: deterministic client generation
- examples/sample.har: synthetic capture to try instantly
- skills/site-to-api: the agent skill

## Tests

```bash
python -m pytest test_site_api.py -v
```

Six tests, including executing the generated client against a fake transport and asserting planted secrets never appear in it. Capture was verified end to end against a local demo site: captured, generated, and the generated client returned live data.
