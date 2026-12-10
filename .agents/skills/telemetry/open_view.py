"""Open views of the Aspire Dashboard in the user's browser.

usage: python3 open_view.py [--print] [view ...]
"""

import argparse
import os
import subprocess
import sys
import urllib.error
import urllib.request
from urllib.parse import quote, urlencode

# The dashboard as seen from the dev container, and from the browser on the host. VS Code tunnels "localhost" addresses
# to the dev container, where no dashboard runs, but leaves *.localhost alone; browsers resolve it to loopback.
INTERNAL = "http://telemetry:18888"
BROWSER_BASE = "http://telemetry.localhost:18888"
START_COMMAND = "docker compose -f .devcontainer/docker-compose.yml up -d --build media-mcp telemetry"


def traces(field: str, condition: str, value: str) -> str:
    """The traces page with one filter; the dashboard expects field and value escaped inside the parameter."""
    return "/traces?" + urlencode({"filters": f"{quote(field, safe='')}:{condition}:{quote(value, safe='')}"})


def metric(instrument: str) -> str:
    return "/metrics/resource/media-mcp?" + urlencode({"meter": "media_server", "instrument": instrument, "duration": 15})


VIEWS = {
    "tools": traces("trace.name", "contains", "tools/call"),
    "errors": traces("trace.status", "equals", "Error"),
    "index": traces("trace.name", "contains", "_pass"),
    "renames": traces("trace.name", "contains", "rename_candidates"),
    "exiftool": traces("trace.name", "contains", "exiftool"),
    "traces": "/traces",
    "logs": "/structuredlogs",
    "warnings": "/structuredlogs?logLevel=warning",
    "metrics": metric("mcp.server.operation.duration"),
    "files": metric("media.index.files"),
}


def dashboard_answers() -> bool:
    try:
        with urllib.request.urlopen(f"{INTERNAL}/health", timeout=5):
            return True
    except urllib.error.HTTPError:
        return True  # It is running, whatever it thinks of its own health.
    except OSError:
        return False


def open_in_browser(url: str) -> bool:
    """Through the VS Code helper, which opens the address on the host."""
    browser = os.environ.get("BROWSER")
    if not browser:
        return False
    try:
        return subprocess.run([browser, url], capture_output=True, timeout=15).returncode == 0
    except OSError, subprocess.TimeoutExpired:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Open views of the Aspire Dashboard.")
    parser.add_argument("--print", action="store_true", dest="print_only", help="print the addresses without opening them")
    parser.add_argument("views", nargs="*", metavar="view", help=", ".join(VIEWS))
    options = parser.parse_args()
    views = options.views or ["tools"]
    unknown = [view for view in views if view not in VIEWS]
    if unknown:
        parser.error(f"unknown view: {', '.join(unknown)}; choose from {', '.join(VIEWS)}")
    if not options.print_only and not dashboard_answers():
        print(f"The dashboard does not answer at {INTERNAL}. Run on the host, from the repository root:", file=sys.stderr)
        print(f"  {START_COMMAND}", file=sys.stderr)
        return 1
    for view in views:
        url = BROWSER_BASE + VIEWS[view]
        opened = not options.print_only and open_in_browser(url)
        print(f"{view}: {url}" + ("" if opened or options.print_only else "  (not opened: open it on the host)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
