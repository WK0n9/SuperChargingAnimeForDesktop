<div align="center">
  <img src="assets/icons/png/voltpulse-128.png" alt="VoltPulse Icon" width="112" height="112" />
  <h1>VoltPulse (超能充能)</h1>
  <p><strong>Flagship smartphone-style full-screen charging animations for Linux desktops</strong></p>
  <p>
    <strong>English</strong> · <a href="README.zh-CN.md">简体中文</a>
  </p>
  <p>
    <img src="https://img.shields.io/badge/Platform-Linux-2ee5ff?style=flat-square&logo=linux&logoColor=white" alt="Linux" />
    <img src="https://img.shields.io/badge/Display-Wayland%20First%20%7C%20X11%20Fallback-6c5cff?style=flat-square" alt="Wayland First" />
    <img src="https://img.shields.io/badge/Renderer-OpenGL%203.3%20Native%204K-1bf5b5?style=flat-square" alt="OpenGL 3.3 Native 4K" />
    <img src="https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" />
    <img src="https://img.shields.io/badge/License-MITNC--1.0-d868ff?style=flat-square" alt="License: MITNC-1.0" />
  </p>
</div>

---

## Overview

**VoltPulse** brings the unmistakable visual flair of flagship smartphone fast-charging overlays to Linux laptops and desktops. Whenever external power (AC adapter or USB-C PD) is plugged in, VoltPulse smoothly fades in a full-screen, hardware-accelerated 60 FPS energy animation displaying your live battery percentage, estimated charging wattage, and a customizable bilingual tagline right beneath the central energy ring:

> **你们的台式机可以快速充电吗**  
> *Can your desktop PC fast-charge?*

Designed with **Wayland first** (`GtkLayerShell` top-level overlay covering panels and docks) and native **4K / HiDPI OpenGL 3.3 GLSL** shaders, VoltPulse runs quietly in the background with near-zero idle CPU usage, includes a modern dark GTK settings panel and menu bar tray icon, and gracefully supports X11 as a compatibility fallback.

---

## Theme Previews

Three built-in real-time GLSL / Cairo themes (rendered at native device resolution up to 4K 3840×2160):

| HyperFluid · 液态星云 *(Default)* | Liquid Emerald · 翡翠液态 | Nebula Conduit · 星云超导 |
| :---: | :---: | :---: |
| ![HyperFluid](docs/previews/hyper_fluid.png) | ![Liquid Emerald](docs/previews/emerald_liquid.png) | ![Nebula Conduit](docs/previews/nebula_conduit.png) |
| Organic harmonic liquid ring + bottom energy rails & rising droplets | Classic luminous emerald fluid ring + bubbling wave pool | Geometric multi-rail photon conduit + blue-to-magenta neon halo |

---

## Key Features

- **Native 4K / HiDPI GPU Rendering**: Analytical SDF OpenGL 3.30 GLSL fragment shaders draw rings, photon conduits, and metaball droplets at full native display resolution (`3840×2160`+); `PangoCairo` renders foreground digits and bilingual typography at native pixel density with grayscale antialiasing. Includes `Native 4K`, `High (1080p)`, and `Balanced (720p)` quality modes plus automatic Cairo / software-GL fallback.
- **Customizable Bilingual Taglines**: Edit both Chinese and English captions freely in the Settings UI, toggle either line on/off, adjust font sizes, switch between 4 built-in presets, or reset to defaults — changes persist to `~/.config/voltpulse/config.json` and apply immediately.
- **Threshold-Aware Power Detection**: Listens directly to Linux kernel `AF_NETLINK` (`NETLINK_KOBJECT_UEVENT`) power supply events with a low-frequency fallback and 300 ms USB-C PD handshake debounce. Reliably detects AC / USB-C plug-in even when laptop battery charge-limit thresholds report `Not charging`.
- **Desktop & Menu Bar Integration**:
  - Custom SVG + multi-size PNG hicolor app icon (`voltpulse`) and `.desktop` launcher with right-click quick actions (*Preview Animation* / *Open Settings*).
  - Resident menu bar / system tray indicator (`AyatanaAppIndicator3` → `AppIndicator3` → pure `Gio.DBus` `StatusNotifierItem` / `dbusmenu`) showing live battery & wattage, one-click preview, quick theme switcher, autostart toggle, and settings access.
  - `systemd --user` service + XDG autostart support.
- **Unobtrusive Dismissal**: Auto-fades cleanly after a configurable duration (default `5.5 s`, or continuous display), immediately fades out on unplug, and optionally dismisses on click, `Esc`, or `Space`.

---

## Installation

### 1. System Dependencies

VoltPulse requires **Python 3.10+**, **PyGObject**, **GTK 3**, **pycairo**, and **PangoCairo** (zero pip dependencies). Installing `gtk-layer-shell` and `libayatana-appindicator` is strongly recommended for Wayland overlay coverage and menu bar tray support.

```bash
# Arch Linux / CachyOS
sudo pacman -S python python-gobject python-cairo gtk3 pango
sudo pacman -S gtk-layer-shell libayatana-appindicator

# Ubuntu / Debian
sudo apt install python3 python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-3.0 gir1.2-pango-1.0
sudo apt install gir1.2-gtklayershell-0.1 gir1.2-ayatanaappindicator3-0.1

# Fedora
sudo dnf install python3 python3-gobject python3-cairo gtk3 pango
sudo dnf install gtk-layer-shell libayatana-appindicator-gtk3
```

> Tip: For crisp Chinese typography, make sure a CJK sans-serif font such as `Noto Sans CJK SC` is installed.

### 2. Install from Source or Release Archive

**From Git repository:**

```bash
git clone https://github.com/WK0n9/SuperChargingAnimeForDesktop.git
cd SuperChargingAnimeForDesktop
bash scripts/install.sh
```

**From release tarball (`voltpulse-1.0.0-linux.tar.gz`):**

```bash
tar -xzf voltpulse-1.0.0-linux.tar.gz
cd voltpulse-1.0.0-linux
bash scripts/install.sh
```

The installer runs a dependency preflight check, installs files into `~/.local/share/voltpulse`, links `~/.local/bin/voltpulse-app`, registers hicolor app & tray icons, installs the `.desktop` entry and `systemd --user` unit, enables XDG autostart, and immediately starts the daemon in active graphical sessions.

### 3. Uninstall

```bash
bash scripts/uninstall.sh
```

Removes program files, icons, launcher, autostart entry, and service while keeping your personal config in `~/.config/voltpulse/config.json`.

---

## Usage & CLI Reference

After installation, launch **VoltPulse** from your application menu, click the menu bar tray icon, or run:

```bash
voltpulse-app settings                        # Open graphical settings window
voltpulse-app preview                         # Preview current theme full-screen
voltpulse-app preview --theme emerald_liquid  # Preview a specific theme
voltpulse-app preview --stats                 # Preview with live per-monitor FPS & backend stats
voltpulse-app test-plug                       # Simulate an external power plug-in event
voltpulse-app status                          # Show daemon, power, and render status (add --json for JSON)
voltpulse-app autostart --enable              # Enable login autostart (--disable to turn off)
voltpulse-app reload                          # Reload manually edited config.json
voltpulse-app quit                            # Stop the background daemon
```

---

## Test Results & Compatibility

### Desktop Environment Verification

| Environment | Session / Backend | Hardware | Status & Observed Behavior |
| :--- | :--- | :--- | :--- |
| **COSMIC Desktop** *(Primary Target)* | Wayland (`GtkLayerShell` + `gtk-glarea` OpenGL 3.3) | Native 4K / HiDPI | **Excellent** — True top-level overlay above panels, crisp native 4K GLSL shaders & typography, smooth 60 FPS playback, tray & power events verified. |
| **XFCE (`xfwm4`)** *(Fallback Mode)* | X11 (`x11-glx` direct swap with dedicated X11 display) | Intel UHD Graphics 620 (KBL GT2), 1920×1080 | **Usable / Fallback** — Reaches steady **60 FPS (~0.3–0.7 ms/frame submission)**, but exhibits a known ~1 s periodic dip under `xfwm4` compositing. Wayland is the primary recommended environment; X11 is kept for compatibility. |
| **Headless / Software GL** | EGL `llvmpipe` / Cairo fallback | CPU software rasterizer | **Verified** — Adaptive resolution scaling protects frame pacing while keeping text at native resolution; 3840×2160 offscreen renders verified across all 3 themes. |

### Automated Test Suite

Run all tests locally:

```bash
python3 -m unittest discover -s tests -v
```

- **Result**: **39 / 39 unit tests passing** (`Ran 39 tests in ~0.7s — OK`)
- **Coverage**:
  - `tests/test_config.py` — Defaults, schema validation, corrupted config fallback, atomic XDG persistence.
  - `tests/test_power.py` — Multi-supply aggregation, battery charge-threshold handling, wattage estimation, Netlink uevent filtering, 300 ms PD debounce.
  - `tests/test_shaders.py` — Physical pixel resolution scaling, headless EGL OpenGL 3.30 shader compilation, linking & drawing for all 3 themes, scaled FBO path.
  - `tests/test_themes_render.py` — Cairo fallback rendering, wattage badge levels, bilingual caption toggles & geometry layouts.
  - `tests/test_tray.py` — `StatusNotifierItem` + `dbusmenu` serialization, ARGB pixmap packing, live updates, graceful degradation without session bus/watcher.
  - `tests/test_render_stats.py` — X11 visual selection (32-bit ARGB vs 24-bit RGB), fallback transitions, adaptive software scaling, MSC/VBlank pacing, `--stats` IPC diagnostics.

---

## Project Structure & Packaging

```text
SuperChargingAnimeForDesktop/
├── assets/icons/           # Custom SVG & multi-size PNG app and tray icons
├── docs/
│   ├── DESIGN_SPEC.md      # Visual design and architecture specification
│   └── previews/           # Compact theme preview screenshots for README
├── scripts/
│   ├── install.sh          # User-level installer (icons, .desktop, systemd, autostart)
│   ├── uninstall.sh        # Clean uninstaller
│   ├── build_release.sh    # Builds dist/voltpulse-1.0.0-linux.tar.gz
│   └── render_previews.py  # Offline Cairo preview renderer (supports --size 3840x2160)
├── tests/                  # 39 unit tests across config, power, shaders, themes, tray & stats
├── voltpulse/
│   ├── themes/             # HyperFluid, Liquid Emerald, Nebula Conduit & shared typography
│   ├── shaders.py          # OpenGL 3.30 GLSL analytical SDF shaders
│   ├── presenter.py        # GPU compositor + cached native-DPI PangoCairo textures
│   ├── overlay.py          # Wayland GtkLayerShell & X11 fullscreen overlay manager
│   ├── x11_gl.py           # Direct GLX X11 fallback presenter
│   ├── power.py            # Netlink uevent & sysfs power supply monitor
│   ├── tray.py             # AyatanaAppIndicator / AppIndicator / Gio.DBus SNI tray
│   ├── settings_ui.py      # Dark GTK 3 settings window
│   ├── daemon.py / ipc.py  # Background daemon & Unix socket IPC
│   └── cli.py / config.py / autostart.py / icons.py / render_stats.py
├── voltpulse-app           # CLI entry point
├── LICENSE                 # MITNC-1.0 license
├── README.md               # English documentation
└── README.zh-CN.md         # Chinese documentation
```

Build a self-contained distributable tarball:

```bash
bash scripts/build_release.sh
# Output: dist/voltpulse-1.0.0-linux.tar.gz
```

---

## License

This project is licensed under the **MIT + NO CLAUDE License (MITNC-1.0)** (`SPDX-License-Identifier: LicenseRef-MITNC-1.0`).

- Permissive MIT-style terms apply to the general public (use, copy, modify, merge, publish, distribute, sublicense, and sell).
- All rights and text/data mining permissions are explicitly excluded for Anthropic, PBC, its affiliates, personnel acting on its behalf, and automated systems/models operated by or for it.
- Note: Because MITNC-1.0 excludes a specific corporate entity, it is a **source-available** license rather than an OSI-approved open-source license. See [LICENSE](LICENSE) for full terms.
