---
name: site-to-api
description: Turn a website into a Python API client from its own network traffic. Use when a site has no public API but loads JSON behind the page, when scraping HTML keeps breaking, or when you need structured data from a site you are allowed to automate.
---

# Site to API

Modern sites load data from their own JSON endpoints. Calling
those endpoints directly is stabler than scraping the HTML they
render into.

## Workflow

1. Capture: `python site_api.py capture <url> --out capture.har`
   Use `--headed` and click around when data loads on interaction.
2. Inspect: `python site_api.py inspect capture.har`
   Check the endpoints found are the data you actually want.
3. Generate: `python site_api.py generate capture.har --out client.py`
4. Read the generated client before running it. Credentials are
   parameters you supply; nothing is copied from the capture.

## Rules

- HAR files contain cookies and auth tokens. Treat a capture
  like a password file: never commit it, never send it to a
  model, delete it when done. This tool redacts secrets from
  everything it derives, but the raw HAR still holds them.
- Only automate sites whose terms allow it, with your own
  account and data you may use. Private endpoints are not a
  public API and can change or block you without notice.
- Generation is deterministic, no model call. If an endpoint is
  missing, the capture did not trigger it; capture again with
  the interaction that loads it.
- Generated clients are a starting point. Add retries, rate
  limits and error handling before relying on one.
