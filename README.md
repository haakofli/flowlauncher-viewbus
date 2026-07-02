# flowlauncher-viewbus

An official, open-source [Flow Launcher](https://www.flowlauncher.com/) plugin for
[viewbus](https://viewbus.app). Search the Azure Service Bus resources viewbus has
indexed and jump the app straight to one — without leaving your keyboard.

It doubles as an **example integration** on viewbus's public local HTTP API (`/v1`,
docs at <https://viewbus.app/developers>). Windows only, because Flow Launcher is.

## Use

1. Have viewbus running.
2. In Flow Launcher, type the keyword `vb` then part of a queue, topic, or subscription name.
3. <kbd>Enter</kbd> brings viewbus to the front on the selected resource.
   <kbd>Shift</kbd>+<kbd>Enter</kbd> → copy its id or path.

If viewbus isn't running, the plugin says so — a failed local connection is the signal.

## How it works

viewbus serves a loopback HTTP API on `127.0.0.1` while it's open. This plugin reads the
per-launch token from `%APPDATA%\viewbus\local-api.json`, calls `GET /v1/search` as you
type, and `POST /v1/focus` on <kbd>Enter</kbd>. Nothing leaves your machine — no account,
no network calls beyond localhost.

## Develop & test locally

Needs Python (Flow Launcher can install one for you) and `pip`.

```powershell
# from the repo root — vendor the flowlauncher helper into ./lib
pip install -r requirements.txt -t ./lib

# smoke-test the JSON-RPC contract without Flow Launcher
python main.py '{\"method\":\"query\",\"parameters\":[\"orders\"]}'
```

To run it inside Flow Launcher, copy or symlink this folder into
`%APPDATA%\FlowLauncher\Plugins\viewbus\`, then reload plugins (or restart Flow Launcher)
and type `vb`.

## Files

- `plugin.json` — Flow Launcher manifest
- `main.py` — entry point (JSON-RPC via the `flowlauncher` helper; HTTP via the standard library)
- `Images/app.png` — icon
- `.github/workflows/release.yml` — vendors `lib/` and publishes a release zip on a `v*` tag
- `docs/plans/` — design notes

## Install

_Once published:_ run `pm install viewbus` in Flow Launcher, or download the latest zip
from [Releases](../../releases).

## License

MIT — free to copy as a starting point for your own viewbus integration.
