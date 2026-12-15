# Goop Launcher: code map

Python + CustomTkinter desktop launcher (Linux and Windows). Start: `python3 GoopLauncher.py`.
`GoopLauncher` (GoopLauncher.py) is one window class built from mixins, one per `goop_app/` module.
Checks: `python3 -m pyflakes GoopLauncher.py goop_app/*.py`, `python3 tests/test_logic.py`, `python3 tests/smoke.py` (opens every page on a copy of Goop).

## Pages (`switch_view(name, section=None)` in GoopLauncher.py)
| View name | What | Built in |
|---|---|---|
| `📚 Library` (LIBRARY_VIEW) | Grid of game covers, filters, store sync | library_page.py |
| `🎮 Game` (DETAIL_VIEW) | One Library game's page (play time, achievements, mods/saves) | library_page.py |
| `🌐 Port Status` | PortWatch ranking of GTA VI ports, GTA VI only | ports.py |
| `📊 Performance` | Recorded sessions, graphs, per-game filter | performance.py, metrics.py |
| `🧩 Mods` / `🌐 Get mods` (TS_VIEW) | Mods, mod sets, Thunderstore, Nexus | mods_saves.py, thunder_page.py, nexus_page.py |
| `🧰 Setup` ("Settings") | Rail of sections, SETUP_SECTIONS in shaders.py | setup.py, settings.py, troubleshoot.py |
| `⚙ GTA VI settings` (GTA_SETTINGS_VIEW) | GTA VI's own settings: tabs Game / Port / Launch / Advanced + first-run welcome card. Opened from GTA VI's game page (Settings button) | setup.py (`_build_gta_settings_view`, `show_gta_section`), settings.py |

The top tabs are only Library, Performance and Mods (nav_items in GoopLauncher.py; drawn by topbar.py).
Settings is for every game: rail groups ALL GAMES / GOOP / HELP. The SETUP_SECTIONS group "GTA VI" (`GTA_SETUP_KEYS`: game, port, launch, advanced) is not in the rail; `switch_view("🧰 Setup", section=<gta key>)` opens GTA_SETTINGS_VIEW on that tab. GTA-only things belong there, not in Settings.

## The game being looked at
- gta_status.py: GTA VI's game page status line (`_refresh_gta_status` → `_gta_status`, `_gta_needs_setup` = "Finish setup") and its Play (`_gta_play_port`). GTA VI's page is the normal game page (`show_game_detail(GTA_ID)`, buttons from `_gta_detail_buttons`).
- game_context.py: `active_game_id` (`GTA_ID = "gta"` or a library id), `switch_active_game`, `is_gta_active`. Mods/Saves/Troubleshoot follow it.
- Opening GTA VI's game page, `🌐 Port Status` or a GTA VI Settings section switches to GTA VI (switch_view).
- `gta_launch` is "Port" or "Steam" (Edit GTA VI in the Library). Port things are hidden when it is Steam.

## Paths (common.py)
- `APP_ROOT` = the code folder (assets, GoopLauncher.py). `DATA_ROOT` = personal data: same as APP_ROOT, but `~/.local/share/goop` in the AppImage (`IS_APPIMAGE`), and `GOOP_DATA_DIR` overrides it.
- Everything personal (config.json, library.json, covers/, ports/, runners/, Saves/, Mods/, performance/, logs/) goes under DATA_ROOT.
- `goop_command()` / `goop_icon()`: how to start Goop again and a stable icon path (menu entries, restarts, nxm handler).

## Other modules
- library.py: library.json, scanning Steam/Epic/GOG/itch, covers, achievements, desktop entries. stores.py: store logins/downloads (Heroic-style).
- install.py / winports.py: installing and building ports (Linux / Windows-only ports). launch.py: starting and stopping games.
- updates.py: port updates and Goop self-update (git pull, ZIP release, or AppImage swap).
- system.py: everything that differs between Linux and Windows. common.py: themes, colors, fonts, small helpers.
- goo.py: pixel goo widgets. goo_pal.py: the slime buddy (Performance, big screen). backdrops.py: falling drops. controller.py / big_screen.py: gamepad and big-screen mode.
- packaging/build-appimage.sh + .github/workflows/appimage.yml: the Linux AppImage (attached to each release).

## Conventions
- Wording is for newcomers: plain words, no jargon. Logs use one emoji prefix.
- Some pages are built once at startup. To see a change, close and reopen Goop.
