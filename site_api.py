"""site-to-api: turn a website into a Python API client.

  python site_api.py capture https://example.com --out capture.har
  python site_api.py inspect capture.har
  python site_api.py generate capture.har --out client.py

Capture drives a real browser with Playwright and records network
traffic to a HAR file. Inspect shows the JSON API endpoints found,
with secrets redacted. Generate writes a standard-library Python
client for those endpoints. No model call anywhere: same capture,
same client, every time.

Only capture sites you are allowed to automate, and respect their
terms of service. Private endpoints change without notice.
"""

import argparse
import json
import sys

from har import load_har, find_endpoints
from generator import generate_client


def cmd_capture(args):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright not installed. "
              "pip install playwright && playwright install chromium")
        return 2
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=not args.headed)
        context = browser.new_context(record_har_path=args.out)
        page = context.new_page()
        page.goto(args.url, wait_until="networkidle",
                  timeout=args.timeout * 1000)
        if args.wait:
            page.wait_for_timeout(args.wait * 1000)
        context.close()
        browser.close()
    print("captured %s -> %s" % (args.url, args.out))
    print("next: python site_api.py inspect %s" % args.out)
    return 0


def cmd_inspect(args):
    endpoints = find_endpoints(load_har(args.har))
    if args.json:
        print(json.dumps(endpoints, indent=2))
        return 0
    print("%d API endpoint(s) found" % len(endpoints))
    for endpoint in endpoints:
        print("\n%s %s://%s%s  (x%d, status %s)"
              % (endpoint["method"], endpoint.get("scheme", "https"), endpoint["host"],
                 endpoint["path_template"], endpoint["calls"],
                 endpoint["statuses"]))
        if endpoint["query_keys"]:
            print("  query: %s" % ", ".join(endpoint["query_keys"]))
        if endpoint["response_shape"]:
            print("  returns: %s" % endpoint["response_shape"])
    return 0


def cmd_generate(args):
    endpoints = find_endpoints(load_har(args.har))
    if not endpoints:
        print("No JSON API endpoints found in %s. The site may "
              "render server-side, or capture needs interaction "
              "(try --headed and click around)." % args.har)
        return 1
    code = generate_client(endpoints, class_name=args.class_name)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(code)
    print("wrote %s with %d method(s)" % (args.out, len(endpoints)))
    return 0


def main():
    parser = argparse.ArgumentParser(prog="site-to-api")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("capture")
    p.add_argument("url")
    p.add_argument("--out", default="capture.har")
    p.add_argument("--headed", action="store_true",
                   help="show the browser so you can click around")
    p.add_argument("--wait", type=int, default=0,
                   help="extra seconds to keep capturing")
    p.add_argument("--timeout", type=int, default=60)
    p.set_defaults(func=cmd_capture)
    p = sub.add_parser("inspect")
    p.add_argument("har")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_inspect)
    p = sub.add_parser("generate")
    p.add_argument("har")
    p.add_argument("--out", default="client.py")
    p.add_argument("--class-name", default="SiteClient")
    p.set_defaults(func=cmd_generate)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
