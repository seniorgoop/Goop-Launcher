<p align="center">
  <img src="assets/goop_logo_256.png" alt="Goop logo" width="128">
</p>

<h1 align="center">Goop Launcher</h1>

<p align="center">A Linux launcher for GTA VI PC ports. It sets up the port, starts the game through Proton, and helps you keep it running smoothly.</p>

> **Unofficial fan project.** Goop Launcher is not affiliated with, endorsed by or connected to Rockstar Games or Take-Two Interactive in any way. *Grand Theft Auto* and *GTA* are trademarks of Take-Two Interactive. Goop doesn't include or share any game files: you need your own copy of the game.

![The Play page](docs/screenshots/play.png)

<p align="center"><img src="docs/screenshots/tour.gif" alt="Switching tabs: the goo tab marker stretches to the new tab and the slime keeps dripping" width="660"></p>

---

## What is a port?

A port is a community project that makes the GTA VI game files run on a PC. Goop doesn't include the game or a port. It downloads and builds the port you pick, points it at **your own copy of the game**, and handles everything needed to start it on Linux.

## Features

### Play
- One **Play** button that starts the game with all your settings, and a **Stop** button to close it.
- An animated pixel-art slime banner.
- **Last session** stats (frame dips, time under 30 FPS, how it compares to before) and a **Next up** list of things worth doing, like backing up your saves.
- A grumpy little slime pet who sits on the Play page. He reacts to your sessions, mutters to himself now and then, and really doesn't like being poked. Poke him ten times and find out.
- An **activity log** at the bottom that shows what Goop is doing in plain language (Ctrl+L to show or hide it).

<p align="center"><img src="docs/screenshots/slime-guy.gif" alt="Poking the slime pet until he explodes and his face splats onto the window" width="660"></p>

### Setup made easy
- **First-time setup** walks you through the two things you need: your game and a port. Green dots show what's done.
- **Find automatically** searches your drives for the game (`game_scarlett_master.exe`).
- **Built-in ports**: LarpCity and VIctory-xmem, the top Linux ports on PortWatch, or paste any Git URL. Goop downloads, updates and builds them for you, with release picking for LarpCity. VIctory-xmem needs an AMD RX 6000 or newer card and builds its own graphics driver on first install.
- **Proton or Wine**: picks up installed Proton versions (including GE-Proton), creates a Wine prefix with one click and launches through UMU. Native, Wine, script, PowerShell and Python launch methods are also available.
- **Check dependencies** and **Install basic packages (Fedora)** buttons for anything missing.

![Launch settings: console, Proton and Wine prefix](docs/screenshots/settings-launch.png)

### Graphics
- **Console profile** (Series X or Series S) and **resolution** (720p up to 4K).
- **Graphics presets**: Quality, Balanced, Performance (FSR upscaling), Native or Port default, applied with your resolution at every launch. Works with LarpCity and VIctory-xmem; Custom URL ports keep their own graphics settings.

### Less stutter
- A dedicated **shader cache** that keeps compiled shaders between sessions, with a size limit you choose.
- Optional **shader recording and precompiling** with Valve's Fossilize, so new shaders are prepared before you play instead of during.
- **GameMode** support so Linux prioritizes the game while it runs.
- **NTSYNC check**: a little after the game starts, Goop checks that it's actually using NTSYNC and tells you how to turn it on if not.
- **Minimize Goop while playing** (on by default): Goop steps aside once the game is running, uses no CPU while hidden, and comes back when the game closes.

![Shader cache settings](docs/screenshots/settings-shaders.png)

### Performance
- Live **GPU, CPU, memory, VRAM and temperature** stats while the game runs (AMD and NVIDIA).
- **MangoHud frame capture**: average FPS, 1% lows and frame times for every session, skipping loading screens.
- Plain-language verdicts such as "Noticeable stutter" or "GPU temperature is fine", with what to try next.
- A chart of your average FPS across sessions, and an **Export report** button.

![The Performance page with live stats, insights and past sessions](docs/screenshots/performance.png)

### Mods
- Add mod files or folders, switch mods off without deleting them, search and remove them.

### Saves
- **Back up your saves** with one click, or automatically every time you press Play.
- **Restore** any earlier backup.

### Ports
- A live **Port status** board from [PortWatch](https://portwatch-vi.xyz/) showing which ports are playable right now, how many testers say they work and Linux FPS where enough people have reported it.

![Port status from PortWatch](docs/screenshots/ports.png)

### Troubleshooting
- **Run checks** tests everything needed to play: game files, port, Proton/UMU, Vulkan driver, audio, GameMode, MangoHud and Fossilize, plus NTSYNC (the kernel's faster thread syncing for Windows games). Every problem comes with how to fix it.
- **Explain an error message**: paste an error, or read it straight from the activity log, and Goop explains what it means and whether it actually matters.
- **Diagnostic report export** with your home folder path removed, safe to share when asking for help.

![Troubleshoot with all checks passed](docs/screenshots/troubleshoot.png)

### Everything else
- **Five color themes**: Slime, Bubblegum, Deep Sea, Ember and Royal. The logo changes color to match.
- **Folders** page with one-click Open buttons for your game, port, saves, backups, mods, Wine prefix, shader cache, sessions and logs.
- **Keyboard shortcuts**: Ctrl+1 to Ctrl+4 switch tabs, Ctrl+, opens Settings, Ctrl+L toggles the activity log.
- **Add to app menu** (Settings → Appearance) so you can start Goop like any other app.
- **Smooth and light on your PC**: 20 fps pixel animations and smooth scrolling, but animations run only while Goop is on screen and focused, so it uses no CPU while you play. It remembers its window size.
- If `config.json` ever gets corrupted, Goop keeps a copy as `config.json.broken` and still opens.

## How to download and install

Goop is built for **Linux** and tested on **Fedora**. Other distributions should work if you install the same packages.

You also need your **own copy of GTA VI** (the folder containing `game_scarlett_master.exe`).

### 1. Install what Goop needs

Fedora:

```bash
sudo dnf install -y git python3 python3-pip python3-tkinter python3-pillow
pip install --user customtkinter
```

Optional, but recommended:

```bash
sudo dnf install -y umu-launcher gamemode mangohud vulkan-tools
```

| Package | What it's for |
|---|---|
| `umu-launcher` | Starts the game through Proton (the usual way to play) |
| `gamemode` | Lets Linux prioritize the game while it runs |
| `mangohud` | Measures FPS and 1% lows on the Performance page |
| `vulkan-tools` | Lets Goop check that your graphics driver works |

Building a port may also need `cargo` and `wine`. The **Install basic packages (Fedora)** button in Settings → Advanced installs these for you.

### 2. Download Goop

Put Goop in any folder you like. It keeps its settings, ports and downloads next to `GoopLauncher.py`, so pick somewhere with a few GB free.

**With Git** (easiest to update later):

```bash
git clone https://github.com/seniorgoop/Goop-Launcher.git ~/Goop
```

**Without Git**: on the GitHub page, click **Code → Download ZIP** and extract it wherever you like.

> This repository is private, so you need to be signed in to GitHub with access to it.

### 3. Start Goop

```bash
python3 ~/Goop/GoopLauncher.py
```

After the first start you can add Goop to your app menu (Settings → Appearance → Add to app menu) and skip the terminal from then on.

The first time, Goop opens on **Setup**:

1. **Game**: click **Find automatically**, or **Browse** to `game_scarlett_master.exe`.
2. **Port**: choose a port and click **Install & build**.
3. When both dots are green, click **Start playing →** and press **Play**.

![Game settings with the game found](docs/screenshots/settings-game.png)

### Updating

If you downloaded with Git:

```bash
cd ~/Goop && git pull
```

Then close and reopen Goop. Your settings, saves, mods and downloaded ports aren't touched by updates.

## Where Goop keeps things

Everything lives in Goop's own folder (the one with `GoopLauncher.py`):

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

None of these are uploaded to GitHub.

## Disclaimer

Goop Launcher is an independent, unofficial fan project made for fun. It has no connection to Rockstar Games or Take-Two Interactive, and nothing here is endorsed by them. All game names and trademarks belong to their owners. Goop doesn't contain, download or distribute any game files; ports are separate community projects that Goop fetches from their own repositories at your request.

## License

Goop Launcher is released under the [MIT License](LICENSE). The bundled pixel fonts in `assets/fonts` keep their own [SIL Open Font License](assets/fonts/OFL.txt).
