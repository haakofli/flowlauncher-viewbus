# viewbus Flow Launcher plugin — design & build plan

**Date:** 2026-07-02
**Repo:** `flowlauncher-viewbus` (new; sibling of `viewbus`, `viewbus-site`, `homebrew-viewbus`)
**Goal:** An official, open-source example integration — a Flow Launcher plugin that
searches viewbus's indexed Service Bus resources and focuses the app on one, using the
public `/v1` local HTTP API. Windows only (Flow Launcher is Windows-only).

Keep it deliberately small: it should read as a *reference* others can copy.

---

## 1. Language decision — Python

**Recommended: Python** (matches Flow Launcher's official `HelloWorldPython` sample).

- Least code, no build toolchain, reads well as an example.
- HTTP is entirely standard-library (`urllib`) — no `requests`.
- Only vendored dependency is Flow Launcher's own `flowlauncher` helper.

**Alternative — C#:** a compiled `IAsyncPlugin` DLL. Faster startup, no Python runtime,
more "native" to Flow Launcher (a .NET app). Heavier to build and read. Worth doing
*later* as a second example if there's demand; Python is the right call for the first.

---

## 2. The viewbus contract (recap)

Everything the plugin needs is on <https://viewbus.app/developers>:

- **Discover:** read `%APPDATA%\viewbus\local-api.json` → `{ port, token }`. Rewritten
  every launch; read it fresh on every call.
- **Auth:** `Authorization: Bearer <token>`. Never send an `Origin` header (`urllib`
  doesn't — nothing to do). Connect to `127.0.0.1` so `Host` stays loopback.
- **Endpoints used:**
  - `GET /v1/search?q=<term>&limit=<n>` → `{ results: [...] }`
  - `POST /v1/focus { id }` → `{ ok: true }` (brings viewbus to the front on that resource)
  - (`GET /v1/status` not needed — a failed connection already *is* the "viewbus is closed" signal.)
- **Result fields used:** `id` (opaque — pass back to focus, don't parse), `displayName`,
  `path`, `resourceType`, `activeCount` / `deadLetterCount` (last-indexed, may be `null`).

---

## 3. UX

- **Action keyword:** `vb` (user-rebindable in Flow Launcher settings).
- **`vb <term>`** → live results as you type (local index, no Azure round-trip, so fast).
- **Each result:**
  - Title = `displayName`
  - SubTitle = `path`, plus counts when present (e.g. `… · 128 active · 4 DLQ`)
  - <kbd>Enter</kbd> → `POST /v1/focus` → viewbus comes to the front on that resource.
  - Context menu (<kbd>Shift</kbd>+<kbd>Enter</kbd>) → *Copy resource id*, *Copy path*.
- **Non-happy states**, each a single informative result row:
  - viewbus not running (file missing or connection refused) → "viewbus isn't running".
  - Empty query → "Search your Service Bus resources".
  - No matches → "No matches for “<term>”".

---

## 4. Repo layout

```
flowlauncher-viewbus/
├─ plugin.json                 # Flow Launcher manifest
├─ main.py                     # entry point (JSON-RPC via the flowlauncher helper)
├─ requirements.txt            # flowlauncher  (installed into ./lib by CI / dev)
├─ lib/                        # vendored deps — gitignored, built by CI
├─ Images/
│  └─ app.png                  # viewbus icon (reuse the app logo)
├─ .github/workflows/release.yml
├─ README.md   LICENSE   .gitignore
└─ docs/plans/2026-07-02-flowlauncher-plugin-design.md   ← this file
```

---

## 5. `plugin.json` (manifest)

```json
{
  "ID": "<generate a fresh GUID>",
  "ActionKeyword": "vb",
  "Name": "viewbus",
  "Description": "Search your Azure Service Bus resources in viewbus and jump to one.",
  "Author": "Håkon Lia",
  "Version": "1.0.0",
  "Language": "python",
  "Website": "https://github.com/haakofli/flowlauncher-viewbus",
  "IcoPath": "Images\\app.png",
  "ExecuteFileName": "main.py"
}
```

`Version` drives Flow Launcher's update check and must match the release tag + the store
manifest entry.

---

## 6. `main.py` (target design)

Uses the official `flowlauncher` helper (subclass `FlowLauncher`, implement `query` /
`context_menu`, expose action methods). HTTP is stdlib. The process is spawned per
JSON-RPC call, so every call re-reads the discovery file — which is exactly what we want
(the token rotates each viewbus launch).

```python
# -*- coding: utf-8 -*-
import json, os, sys, urllib.error, urllib.parse, urllib.request

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
from flowlauncher import FlowLauncher

ICON = "Images/app.png"
DISCOVERY = os.path.join(os.environ.get("APPDATA", ""), "viewbus", "local-api.json")


def connect():
    """(base_url, token) or None if viewbus isn't running."""
    try:
        with open(DISCOVERY, encoding="utf-8") as f:
            info = json.load(f)
        return f"http://127.0.0.1:{info['port']}", info["token"]
    except (OSError, ValueError, KeyError):
        return None


def request(base, token, path, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Authorization": f"Bearer {token}"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=2) as resp:
        return json.load(resp)


def note(title, subtitle):
    return [{"Title": title, "SubTitle": subtitle, "IcoPath": ICON}]


class Viewbus(FlowLauncher):
    def query(self, query):
        conn = connect()
        if conn is None:
            return note("viewbus isn't running", "Open viewbus, then search your queues and topics here.")
        base, token = conn
        term = query.strip()
        if not term:
            return note("Search your Service Bus resources", "Type a queue, topic, or subscription name.")
        try:
            qs = urllib.parse.urlencode({"q": term, "limit": 12})
            results = request(base, token, f"/v1/search?{qs}").get("results", [])
        except (urllib.error.URLError, ValueError):
            return note("viewbus isn't running", "Couldn't reach the local API.")
        if not results:
            return note(f"No matches for “{term}”", "Try another name.")
        return [self.result(r) for r in results]

    def result(self, r):
        counts = []
        if r.get("activeCount") is not None:
            counts.append(f"{r['activeCount']} active")
        if r.get("deadLetterCount"):
            counts.append(f"{r['deadLetterCount']} DLQ")
        subtitle = r.get("path", "")
        if counts:
            subtitle += "   ·   " + " · ".join(counts)
        return {
            "Title": r.get("displayName", r["id"]),
            "SubTitle": subtitle,
            "IcoPath": ICON,
            "JsonRPCAction": {"method": "focus", "parameters": [r["id"]]},
            "ContextData": [r["id"], r.get("path", "")],
        }

    def context_menu(self, data):
        rid, path = (list(data) + ["", ""])[:2]
        return [
            {"Title": "Copy resource id", "SubTitle": rid, "IcoPath": ICON,
             "JsonRPCAction": {"method": "copy", "parameters": [rid]}},
            {"Title": "Copy path", "SubTitle": path, "IcoPath": ICON,
             "JsonRPCAction": {"method": "copy", "parameters": [path]}},
        ]

    def focus(self, resource_id):
        conn = connect()
        if conn:
            base, token = conn
            try:
                request(base, token, "/v1/focus", method="POST", body={"id": resource_id})
            except urllib.error.URLError:
                pass

    def copy(self, text):
        # Flow Launcher's built-in clipboard method (verify exact name during build).
        return {"method": "Flow.Launcher.CopyToClipboard", "parameters": [text]}


if __name__ == "__main__":
    Viewbus()
```

**To verify during implementation:** the exact built-in clipboard method name
(`Flow.Launcher.CopyToClipboard`) — if it differs, drop the context menu for the MVP.

---

## 7. Milestones

1. **Skeleton** — README, LICENSE (MIT), .gitignore, this plan. *(done)*
2. **Manifest + icon** — `plugin.json` (fresh GUID), `Images/app.png` (reuse the viewbus logo).
3. **MVP `main.py`** — discovery → search → focus, plus the three non-happy states.
4. **Local test loop** — copy the folder into
   `%APPDATA%\FlowLauncher\Plugins\viewbus\`, reload plugins (or restart Flow), type
   `vb `. Test with viewbus running *and* closed.
5. **Polish** — counts in subtitles, context-menu copy, 2s timeouts, min-query handling.
6. **Release workflow** — `.github/workflows/release.yml`: on a `v*` tag, `pip install -r
   requirements.txt -t ./lib`, zip the plugin folder, attach the zip to a GitHub Release.
7. **Publish** — create the public GitHub repo `haakofli/flowlauncher-viewbus`, push, tag
   `v1.0.0`; then PR a `viewbus-<guid>.json` entry to
   `Flow-Launcher/Flow.Launcher.PluginsManifest` with `UrlDownload` (release zip),
   `UrlSourceCode`, and `IcoPath` (jsDelivr CDN URL). Store CI picks up updates ~every 3h.

---

## 8. Cross-repo follow-ups (announce before editing those repos)

- **viewbus-site** — add an "Official example: Flow Launcher plugin" link on the
  `/developers` page once the plugin is published. This is a `viewbus-site` change, so
  surface it before touching that repo.
- **viewbus README / wiki** — optionally list the plugin under integrations.

---

## 9. Open decisions (confirm before/at implementation)

- **Action keyword** — default `vb`? (short, memorable, low collision risk).
- **License** — MIT assumed (added). Change if you prefer another.
- **GitHub repo** — `haakofli/flowlauncher-viewbus`, public.
- **Icon** — reuse the exact app logo from the `viewbus` repo, or a plugin-specific mark?

---

## 10. Notes on safety

- The token is read from a file only the current user can read; all traffic is to
  `127.0.0.1`. Nothing secret is ever committed to this repo.
- The plugin is read-plus-focus only — it can't purge, resend, or change anything, because
  the `/v1` API can't either.
