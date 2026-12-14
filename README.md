# codex-tui

A standalone sidebar for Codex CLI. Run `codex-side` in a project directory to open Codex in your existing terminal. The original `codex` command stays available.

## Run

Use Python 3.11 or newer, an installed and signed-in Codex CLI, and a terminal with SGR mouse reporting. Developed on macOS. The sidebar requires at least 80 columns and 19 rows.

```sh
git clone https://github.com/ToThangGTVT/codex-tui.git
cd codex-tui
python3 -m codex_sidebar
```

To install the command in an isolated environment, run `pipx install .` from the repository. Remove it with `pipx uninstall codex-tui-sidebar`. There are no third-party Python runtime dependencies.

## Controls

| Action | Control |
| --- | --- |
| Start a new chat in the same directory | Click **+ New** |
| Resume a chat from this exact directory | Click either line of a recent session |
| Return to the previous open chat | Ctrl + backslash |
| Toggle the sidebar | F2 or Ctrl + ] |

Switching keeps other Codex processes running. Exiting a chat returns to the previous open chat. Closing the terminal can interrupt active work.

## Usage and local data

Context usage follows the active chat. The 5-hour and 7-day meters share one account poll every 60 seconds. A tilde marks cached data. Green means below 50%, yellow means 50–79%, and red means 80% or higher.

The wrapper reads session logs and the local SQLite thread index from `CODEX_HOME` (default `~/.codex`). It requests usage through the local Codex app server. It relies on Codex terminal behavior and local data formats that may change with CLI updates. Session titles may appear on screen.

Run the tests with `python3 -m unittest discover -s tests`.
