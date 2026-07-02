# -*- coding: utf-8 -*-
"""viewbus — a Flow Launcher plugin.

Searches the Azure Service Bus resources viewbus has indexed and focuses the app
on one, using viewbus's local HTTP API (see https://viewbus.app/developers).
Everything stays on 127.0.0.1 — the per-launch token is read from the discovery
file, and a failed connection simply means viewbus is closed.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

# Vendored dependencies (the `flowlauncher` helper) live in ./lib.
sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))

from flowlauncher import FlowLauncher

ICON = "Images/app.png"
DISCOVERY = os.path.join(os.environ.get("APPDATA", ""), "viewbus", "local-api.json")
SEARCH_LIMIT = 12
TIMEOUT = 2  # seconds


def connect():
    """Return (base_url, token), or None when viewbus isn't running."""
    try:
        with open(DISCOVERY, encoding="utf-8") as f:
            info = json.load(f)
        return "http://127.0.0.1:{}".format(info["port"]), info["token"]
    except (OSError, ValueError, KeyError):
        return None


def api(base, token, path, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Authorization": "Bearer {}".format(token)}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.load(resp)


def note(title, subtitle):
    """A single, non-actionable info row."""
    return [{"Title": title, "SubTitle": subtitle, "IcoPath": ICON}]


_GUID = re.compile(r"^[0-9a-fA-F-]{36}$")
_SKIP = {"topics", "queues", "subscriptions", "namespaces", "providers",
         "Microsoft.ServiceBus", "resourceGroups"}


def location(path):
    """Compact `resource-group › namespace [› topic]` trail: drop the subscription
    GUID, the ARM keyword segments, and the leaf name (already shown as the title)."""
    parts = [p for p in path.split("/") if p]
    if parts and _GUID.match(parts[0]):
        parts = parts[1:]
    parts = [p for p in parts if p not in _SKIP]
    if len(parts) > 1:
        parts = parts[:-1]
    return " › ".join(parts)


class Viewbus(FlowLauncher):
    def query(self, query):
        conn = connect()
        if conn is None:
            return note(
                "viewbus isn't running",
                "Open viewbus, then search your queues and topics from here.",
            )
        base, token = conn
        term = query.strip()
        if not term:
            return note(
                "Search your Service Bus resources",
                "Type part of a queue, topic, or subscription name.",
            )
        try:
            qs = urllib.parse.urlencode({"q": term, "limit": SEARCH_LIMIT})
            results = api(base, token, "/v1/search?" + qs).get("results", [])
        except (urllib.error.URLError, ValueError, OSError):
            return note("viewbus isn't running", "Couldn't reach the local API.")
        if not results:
            return note("No matches for “{}”".format(term), "Try a different name.")
        return [self._result(r) for r in results]

    def _result(self, r):
        name = r.get("displayName") or r["id"]
        active = r.get("activeCount")
        dlq = r.get("deadLetterCount")
        counts = []
        if active is not None:
            counts.append("{} active".format(active))
        if dlq:  # only surface dead letters when there are some
            counts.append("{} dead-letter".format(dlq))
        loc = location(r.get("path", ""))
        summary = " · ".join(counts)
        subtitle = "{}   —   {}".format(summary, loc) if summary and loc else (summary or loc)
        return {
            "Title": name,
            "SubTitle": subtitle,
            "SubTitleToolTip": r.get("path", ""),
            "IcoPath": ICON,
            "JsonRPCAction": {"method": "focus", "parameters": [r["id"]]},
            "ContextData": [r["id"], r.get("path", "")],
        }

    def context_menu(self, data):
        resource_id, path = (list(data or []) + ["", ""])[:2]
        items = [{
            "Title": "Copy resource id",
            "SubTitle": resource_id,
            "IcoPath": ICON,
            # Flow Launcher's built-in clipboard action — no plugin round-trip.
            "JsonRPCAction": {"method": "Flow.Launcher.CopyToClipboard", "parameters": [resource_id]},
        }]
        if path:
            items.append({
                "Title": "Copy path",
                "SubTitle": path,
                "IcoPath": ICON,
                "JsonRPCAction": {"method": "Flow.Launcher.CopyToClipboard", "parameters": [path]},
            })
        return items

    def focus(self, resource_id):
        conn = connect()
        if conn is None:
            return
        base, token = conn
        try:
            api(base, token, "/v1/focus", method="POST", body={"id": resource_id})
        except (urllib.error.URLError, ValueError, OSError):
            pass


if __name__ == "__main__":
    Viewbus()
