<p align="center">
  <img src="docs/art/banner.png" alt="Goop Launcher: a Linux and Windows launcher for GTA VI PC ports" width="100%">
</p>

<p align="center">
  A game library for all your games (your own, plus your Steam, Epic, GOG and itch.io games), with built-in support for GTA VI PC ports. Goop sets up the port, starts the game (through Proton on Linux), and helps you keep it running smoothly.
</p>

<p align="center">
  <img alt="Platform: Linux and Windows" src="https://img.shields.io/badge/platform-Linux%20%7C%20Windows-b4e430?labelColor=1c2216">
  <img alt="Tested on Fedora" src="https://img.shields.io/badge/tested%20on-Fedora-b4e430?labelColor=1c2216">
  <img alt="Python 3" src="https://img.shields.io/badge/Python-3-b4e430?labelColor=1c2216">
  <a href="https://github.com/seniorgoop/Goop-Launcher/releases/latest"><img alt="Version 2.10.1" src="https://img.shields.io/badge/version-2.10.1-b4e430?labelColor=1c2216"></a>
  <a href="LICENSE"><img alt="License: GPL-3.0" src="https://img.shields.io/badge/license-GPL--3.0-b4e430?labelColor=1c2216"></a>
</p>

<p align="center">
  <a href="#screenshots">Screenshots</a> ·
  <a href="#installation">Installation</a> ·
  <a href="#features">Features</a> ·
  <a href="#how-to-use">How to use</a> ·
  <a href="#updating">Updating</a> ·
  <a href="#play-from-steam">Steam</a> ·
  <a href="#reference">Reference</a> ·
  <a href="#license">License</a> ·
  <a href="https://github.com/seniorgoop/Goop-Launcher/issues/new/choose">Report a bug</a>
</p>

> [!IMPORTANT]
> **Unofficial fan project.** Goop Launcher is not affiliated with, endorsed by or connected to Rockstar Games or Take-Two Interactive. *Grand Theft Auto* and *GTA* are trademarks of Take-Two Interactive. Goop does **not** include, download or share any game files: you need your own copy of the game.

<table align="center">
  <tr>
    <td align="center" width="50%" valign="top">
      <b>LarpCity</b><br>
      <img alt="LarpCity: built in" src="https://img.shields.io/badge/status-built%20in-b4e430?labelColor=1c2216"><br>
      Pick any release, Goop downloads and builds it
    </td>
    <td align="center" width="50%" valign="top">
      <b>VIctory-xmem</b><br>
      <img alt="VIctory-xmem: built in" src="https://img.shields.io/badge/status-built%20in-b4e430?labelColor=1c2216"><br>
      Needs an AMD RX 6000 or newer, builds its own graphics driver on first install
    </td>
  </tr>
</table>

<p align="center"><sub>Any other port can be added by pasting its Git URL.</sub></p>

---

<a name="screenshots"></a>
## <img src="docs/art/icon-camera.png" width="26" align="top"> Screenshots

<p align="center">
  <img src="docs/screenshots/library.png" alt="Goop Launcher: the Library" width="100%">
</p>

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/game.png" alt="Game page"><br><sub><b>Game page</b>: play time, Play, mods, saves, shortcuts and fixes for one game</sub></td>
    <td width="50%"><img src="docs/screenshots/play.png" alt="GTA VI page"><br><sub><b>GTA VI</b>: quick settings, last session and what to do next</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/performance.png" alt="Performance page"><br><sub><b>Performance</b>: how each session ran, and why</sub></td>
    <td width="50%"><img src="docs/screenshots/troubleshoot.png" alt="Troubleshoot page"><br><sub><b>Troubleshoot</b>: every check needed to play, with fixes</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/get-mods.png" alt="Get mods page"><br><sub><b>Get mods</b>: install mods from Thunderstore and Nexus Mods in one click</sub></td>
    <td width="50%"></td>
  </tr>
</table>

<p align="center"><img src="docs/screenshots/tour.gif" alt="Switching tabs: the goo tab marker stretches to the new tab" width="660"><br><sub>The goo tab marker stretching between tabs</sub></p>

<a name="installation"></a>
## <img src="docs/art/icon-update.png" width="26" align="top"> Installation

You need your own copy of the game (the folder with `game_scarlett_master.exe`), a graphics card that supports Vulkan, and a few GB free for ports and downloads. Goop keeps everything next to `GoopLauncher.py`, so put it somewhere with room.

### <img src="docs/art/icon-launch.png" width="22" align="top"> Linux

**Easiest: the AppImage.** Download `Goop-Launcher-…-x86_64.AppImage` from the [latest release](https://github.com/seniorgoop/Goop-Launcher/releases/latest), then make it runnable and open it:

```bash
chmod +x Goop-Launcher-*-x86_64.AppImage
./Goop-Launcher-*-x86_64.AppImage
```

Python and everything else Goop needs come inside it. It keeps your data in `~/.local/share/goop`, and **Update Goop** swaps in the new AppImage for you.

**Or run it from source** (the steps below), which gives you Git updates:

**1. Install what Goop needs.** Open the block for your system and paste it into a terminal.

<details open>
<summary><b>Fedora</b></summary>

```bash
sudo dnf install -y git python3 python3-pip python3-tkinter python3-pillow
pip install --user customtkinter keyring websocket-client

# Recommended
sudo dnf install -y umu-launcher gamemode mangohud vulkan-tools
```

</details>

<details>
<summary><b>Ubuntu, Debian, Linux Mint</b></summary>

```bash
sudo apt install -y git python3 python3-pip python3-tk python3-pil
python3 -m pip install --user --break-system-packages customtkinter keyring websocket-client

# Recommended
sudo apt install -y gamemode mangohud vulkan-tools
```

`umu-launcher` isn't in Ubuntu's repositories: get the `.deb` from its [releases page](https://github.com/Open-Wine-Components/umu-launcher/releases). `--break-system-packages` only installs CustomTkinter for your user; it doesn't touch system Python.

</details>

<details>
<summary><b>Arch, Manjaro, EndeavourOS</b></summary>

```bash
sudo pacman -S --needed git python python-pip tk python-pillow
python -m pip install --user --break-system-packages customtkinter keyring websocket-client

# Recommended
sudo pacman -S --needed umu-launcher gamemode mangohud vulkan-tools
```

</details>

<details>
<summary>What the recommended packages do</summary>

| Package | What it's for |
|---|---|
| `umu-launcher` | Starts the game through Proton (the usual way to play) |
| `gamemode` | Lets Linux prioritize the game while it runs |
| `mangohud` | Measures FPS and 1% lows on the Performance page |
| `vulkan-tools` | Lets Goop check that your graphics driver works |

Building a port may also need `cargo` and `wine`. On Fedora, **Settings → Advanced → Install basic packages** installs them for you.

</details>

**2. Download and start Goop.**

```bash
git clone https://github.com/seniorgoop/Goop-Launcher.git ~/Goop
python3 ~/Goop/GoopLauncher.py
```

No Git? Click **Code → Download ZIP** on this page and extract it wherever you like. Goop still updates itself: when a new release is out, click **Update Goop** on the Library page. After the first start, **Settings → Launch → Add to app menu** lets you open Goop like any other app.

<a name="windows"></a>
### <img src="docs/art/icon-chip.png" width="22" align="top"> Windows

Windows 10 and 11, with the Windows ports LarpCity, Vodka and FoxHound.

**1. Download Goop.** With [Git for Windows](https://git-scm.com/download/win) installed:

```powershell
git clone https://github.com/seniorgoop/Goop-Launcher.git $HOME\Goop
```

No Git? Click **Code → Download ZIP** and extract it. Goop still updates itself from new releases (**Update Goop** on the Library page).

**2. Double-click `Install Goop.cmd`** in the Goop folder. It installs Python if you don't have it, adds the two libraries Goop needs, puts Goop in your Start menu and opens it. If Windows says "Windows protected your PC", click **More info → Run anyway**. After that, open Goop from the Start menu.

<details>
<summary>How Windows differs from Linux</summary>

| On Linux | On Windows |
|---|---|
| MangoHud records every frame | **PresentMon** records every frame. Goop downloads it the first time you turn on **Measure every frame**, and Windows asks once to allow it; sign out and back in after saying yes. |
| GameMode | **Run the game at high priority** |
| Proton, Wine prefix, NTSYNC | Not needed: the game runs directly on Windows |
| Shader precompiling | Not needed: your graphics driver keeps its own shader cache |
| Desktop notifications | **Windows notifications** when a port finishes installing while Goop is in the background |

MangoHud's in-game FPS overlay has no Windows version; the Steam overlay or your graphics driver's overlay (AMD Adrenalin, NVIDIA app) can show FPS instead. Graphics card temperature shows for NVIDIA cards only, because Windows doesn't report it for other cards.

</details>

<details>
<summary>Set it up by hand instead</summary>

1. Install Python 3 from [python.org](https://www.python.org/downloads/windows/). Tick **Add python.exe to PATH**, and keep **tcl/tk and IDLE** ticked (it's on by default).
2. In **PowerShell**, install the two libraries and start Goop:

   ```powershell
   py -m pip install customtkinter pillow keyring websocket-client
   py $HOME\Goop\GoopLauncher.py
   ```

3. In Goop, **Settings → Launch → Add to Start menu** lets you open it from the Start menu, without a console window.

</details>

<a name="features"></a>
## <img src="docs/art/icon-star.png" width="26" align="top"> Features

<table>
  <tr>
    <td colspan="2" valign="top"><img src="docs/art/icon-game.png" width="22" align="top"> <b>Library</b><br>All your games on one page with their cover art and play time. The <b>+</b> tile adds any program (a Linux game, or a Windows <code>.exe</code> run through <b>Proton</b> or <b>Wine</b>, each in its own prefix), with the Proton version, launch options and environment variables per game. Goop also brings in your installed <b>Steam</b>, <b>Epic</b> (Epic Games Launcher, or Heroic and Legendary on Linux) and <b>GOG</b> (Heroic, or GOG Galaxy on Windows) games by itself and keeps them in sync every minute and whenever you come back to Goop (installed games in, uninstalled ones out; <b>Sync games</b> does it right away). Games you own on Steam, <b>Epic</b> or <b>GOG</b> but haven't installed show as grey tiles: press Install on the tile, and Uninstall on the game's page (Epic and GOG go through Legendary and gogdl, which Goop downloads when you ask, logged in under Settings → Launch → Saved logins). Epic and GOG games installed by Goop are checked for <b>updates</b> every few minutes, and the game's page gets an <b>Update</b> button when one is ready. The 📺 button by Settings opens <b>big screen mode</b> for a TV and a controller. <b>Search</b>, <b>filter</b> by store or favorites, <b>sort</b> by name, play time or last played, and <b>hide</b> games you don't want to see. Click a cover for the game's own <b>page</b> with its play time, recent sessions, mods, saves and fixes, and <b>Shortcut</b> puts the game on your desktop or app menu. Every game gets <b>GameMode</b>, <b>FPS recording</b> and <b>save backups</b> (Settings → Playing), and its sessions show up on the Performance page.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/art/icon-play.png" width="22" align="top"> <b>Play</b><br>One <b>Play</b> button that starts the game with all your settings, and <b>Stop</b> to close it. <b>Quick settings</b> for console, resolution and graphics, your <b>GTA VI screenshots</b> (only ones taken while playing), <b>Last session</b> stats and a <b>Next up</b> list, like backing up your saves. An <b>activity log</b> explains what Goop is doing in plain language (Ctrl+L).</td>
    <td width="50%" valign="top"><img src="docs/art/icon-launch.png" width="22" align="top"> <b>Easy setup</b><br>First-time setup walks you through the game and a port, with green dots for what's done. <b>Find automatically</b> searches your drives for the game. Goop downloads, updates and builds the port for you, checks there's enough free space first, and picks a graphics preset that suits your card.</td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/art/icon-port.png" width="22" align="top"> <b>Proton or Wine</b><br>Picks up installed Proton versions, and <b>Settings → Playing → GE-Proton</b> downloads, updates and removes GE-Proton for you. Creates a Wine prefix in one click and launches through UMU. Native, Wine, script, PowerShell and Python launch methods are also available.</td>
    <td valign="top"><img src="docs/art/icon-look.png" width="22" align="top"> <b>Graphics</b><br><b>Console profile</b> (Series X or S), <b>resolution</b> (720p to 4K) and <b>presets</b>: Quality, Balanced, Performance (FSR), Native or Port default. Applied at every launch for LarpCity and VIctory-xmem.</td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/art/icon-shaders.png" width="22" align="top"> <b>Less stutter</b><br>A dedicated <b>shader cache</b> with a size limit you choose, optional <b>shader precompiling</b> with Valve's Fossilize, <b>GameMode</b> support and an <b>NTSYNC check</b> after the game starts.</td>
    <td valign="top"><img src="docs/art/icon-chart.png" width="22" align="top"> <b>Performance</b><br>Every session you play, color-coded by how smoothly it ran. A pixel FPS graph with the average and worst dip marked; point at any moment to see that minute's FPS, stutters, GPU load and video memory. Goo bars show how hard your <b>graphics card, video memory, processor and RAM</b> worked (AMD and NVIDIA), and the slime tells you what slowed it down. Each session says <b>what changed since the one before</b> (Proton, upscaler, port version, driver…) and how much your FPS moved. Your <b>total play time</b> sits above the list. Goop also tells you which setting has <b>run best for you</b>, and you can <b>label</b>, <b>copy</b> (a short summary for asking for help) or <b>delete</b> sessions. FPS comes from <b>MangoHud</b> (<b>PresentMon</b> on Windows).</td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/art/icon-saves.png" width="22" align="top"> <b>Mods and saves</b><br>For <b>every game</b>: pick the game at the top, and it gets its own mods folder, save folder, backups and mod sets. <b>Find</b> looks for a game's saves in its Proton folder and Steam Cloud. Add, switch off, search and remove mods, and save <b>mod sets</b> to switch between in one pick. <b>Get mods</b> browses <b>Thunderstore</b> for the picked game and installs mods with their dependencies and BepInEx in one click; connect <b>Nexus Mods</b> and its <b>Mod Manager Download</b> buttons send mods straight into Goop. <b>Back up your saves</b> with one click (with an optional note, like “before the final mission”) or automatically on every Play and every 30 minutes while you play, and <b>restore</b> any earlier backup. <b>Sync folder</b> keeps a copy of each game's saves in a Dropbox, Nextcloud or Syncthing folder, and before you play Goop offers the newer save from your other PC.</td>
    <td valign="top"><img src="docs/art/icon-globe.png" width="22" align="top"> <b>Ports</b><br>On the GTA VI page: a live <b>Port status</b> board from <a href="https://portwatch-vi.xyz/">PortWatch</a>: which ports are playable right now, how many testers say they work, and Linux FPS where enough people reported it.</td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/art/icon-troubleshoot.png" width="22" align="top"> <b>Troubleshooting</b><br><b>Run checks</b> tests game files, port, Proton/UMU, Vulkan, audio, GameMode, MangoHud, Fossilize and NTSYNC, with a fix for every problem. If the game crashes, Goop tells you <b>what probably went wrong</b> right away, with a pop-up if Goop isn't in front. After a game update, Goop warns you before you play, since ports often need an update too. <b>Explain an error message</b> tells you what an error means and whether it matters.</td>
    <td valign="top"><img src="docs/art/icon-chip.png" width="22" align="top"> <b>Light on your PC</b><br><b>Minimize Goop while playing</b> is on by default. Animations run only while Goop is on screen and focused, so it uses no CPU while you play. A diagnostic report export strips your home folder path. Your Epic, GOG and Nexus logins are kept in your system's <b>keyring</b>, never in a file, and <b>Log out everywhere</b> (Settings → Launch) forgets them all.</td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/art/icon-game.png" width="22" align="top"> <b>Steam and updates</b><br>Add Goop to Steam with <code>--play --exit-on-close</code> for the overlay, controller settings and Remote Play. Goop checks for its own updates on startup and updates in one click. It also tells you when your <b>port has a newer version</b>.</td>
    <td valign="top"><img src="docs/art/icon-blob.png" width="22" align="top"> <b>Themes and the slime pet</b><br>Five color themes: Slime, Bubblegum, Deep Sea, Ember and Royal, with a logo to match, and a <b>TV text size</b> for the couch. A little slime buddy on the Play page says hi, comments on your settings and sessions, and chats now and then. Poke him once and he giggles; keep poking and he gets grumpy (don't push it).</td>
  </tr>
</table>

<a name="how-to-use"></a>
## <img src="docs/art/icon-play.png" width="26" align="top"> How to use

**1. Set up your game.** Goop opens on **Setup** the first time. Under **Game**, click **Find automatically**, or **Browse** to `game_scarlett_master.exe`.

**2. Pick a port.** Under **Port**, choose LarpCity or VIctory-xmem (or paste a Git URL) and click **Install & build**.

**3. Play.** When both dots are green, click **Start playing →** and press **Play**. Goop steps aside while the game runs and comes back when it closes.

**4. Tune it (optional).** After a session, the **Performance** page shows how it ran, what slowed it down and what to try next. Graphics presets, shader settings and Proton versions are all in **Settings**.

<p align="center"><img src="docs/screenshots/settings-game.png" alt="Game settings with the game found" width="80%"></p>

<a name="updating"></a>
## <img src="docs/art/icon-refresh.png" width="26" align="top"> Updating

If you downloaded Goop with Git, it checks for updates each time it opens. When there's one, an **Update Goop** item appears on the Play page: click it and Goop updates and restarts.

You can also update by hand:

```bash
cd ~/Goop && git pull
```

Your settings, saves, mods and downloaded ports aren't touched by updates.

<a name="play-from-steam"></a>
## <img src="docs/art/icon-game.png" width="26" align="top"> Play from Steam

Adding Goop to Steam gives you the Steam overlay, controller settings and Remote Play.

1. In Goop, open **Settings → Launch** and click **Add to app menu**.
2. In Steam: **Games → Add a Non-Steam Game to My Library**, tick **Goop Launcher** and click **Add Selected Programs**.
3. Right-click it in your Steam library → **Properties**, and put this in **Launch Options**:

```
--play --exit-on-close
```

Goop then starts the game right away and closes when the game does. The same options work from any shortcut or terminal:

| Option | What it does |
|---|---|
| `--play` | Presses Play as soon as Goop opens |
| `--console s` / `--console x` | Series S or Series X for this start only; your saved choice stays as it is |
| `--exit-on-close` | Closes Goop when the game exits, so Steam sees the session end |

Right-clicking Goop in your app menu also offers **Play GTA VI**. If you added Goop to the app menu before this option existed, remove it and add it again.

<a name="reference"></a>
## <img src="docs/art/icon-folders.png" width="26" align="top"> Reference

### <img src="docs/art/icon-saves.png" width="22" align="top"> Where Goop keeps things

Everything lives in Goop's own folder (the one with `GoopLauncher.py`), or in `~/.local/share/goop` for the AppImage. None of it is uploaded to GitHub.

| Folder | Contents |
|---|---|
| `config.json` | Your settings |
| `ports/` | Downloaded and built ports |
| `runners/` | Proton and launch tools |
| `shaders/` | Shader cache |
| `Saves/` | Save backups |
| `Mods/` | Your mods |
| `performance/` | Recorded play sessions |
| `logs/` | Goop's log file |

If `config.json` ever gets corrupted, Goop keeps a copy as `config.json.broken` and still opens.

### <img src="docs/art/icon-keyboard.png" width="22" align="top"> Keyboard shortcuts

| Keys | Action |
|---|---|
| Ctrl+1 to Ctrl+3 | Switch tabs (Library, Performance, Mods) |
| Ctrl+, | Open Settings |
| Ctrl+L | Show or hide the activity log |

### <img src="docs/art/icon-game.png" width="22" align="top"> Controller

You can use all of Goop with a gamepad (Xbox, PlayStation, 8BitDo and most others). Press any button and a highlight appears. Move it around like on a console. Text boxes open an on-screen keyboard, menus open a list, and Browse opens a folder browser. Goop only listens while it is the window in front, so it never gets in the way of the game. The highlighted control acts as if the mouse were on it, so the Settings icons show their names and buttons light up. Move the mouse and the highlight goes away.

On Windows, Goop reads controllers through XInput, so Xbox controllers work right away. A PlayStation or other controller works once Steam Input (with Steam open) or DS4Windows makes it look like an Xbox one.

<img src="docs/screenshots/controller.png" alt="The controller highlight on the Play page, with button hints next to Settings" width="640">

| Button | Action |
|---|---|
| D-pad or left stick | Move the highlight |
| A | Select |
| B | Back (close a popup, or go back to Play) |
| LB / RB | Switch pages |
| Right stick | Scroll |
| On the keyboard: X / Y / LB / Start | Delete / Space / Shift / Done |

<details>
<summary><b>The Folders page</b></summary>

&nbsp;

**Settings → Folders** has one-click **Open** buttons for your game, port, saves, backups, mods, Wine prefix, shader cache, sessions and logs (on Windows, everything but the Wine prefix and shader cache).

</details>

<details>
<summary><b>What is a port?</b></summary>

&nbsp;

A port is a community project that makes the GTA VI game files run on a PC. Goop doesn't include the game or a port. It downloads and builds the port you pick from its own repository, points it at **your own copy of the game**, and handles everything needed to start it on Linux.

</details>

## Disclaimer

Goop Launcher is an independent, unofficial fan project made for fun. It has no connection to Rockstar Games or Take-Two Interactive, and nothing here is endorsed by them. All game names and trademarks belong to their owners. Goop doesn't contain, download or distribute any game files; ports are separate community projects that Goop fetches from their own repositories at your request.

## License

Copyright (c) 2026 seniorgoop. Goop Launcher is released under the [GNU General Public License v3.0](LICENSE): you can use, share and change it, and if you share a changed version, you must share its source code under the same license. The bundled pixel fonts in `assets/fonts` keep their own [SIL Open Font License](assets/fonts/OFL.txt).
