<div align="center">
  <img src="assets/icons/png/voltpulse-128.png" alt="VoltPulse 图标" width="112" height="112" />
  <h1>VoltPulse（超能充能）</h1>
  <p><strong>专为 Linux 桌面打造的旗舰手机级全屏充电动画特效软件</strong></p>
  <p>
    <a href="README.md">English</a> · <strong>简体中文</strong>
  </p>
  <p>
    <img src="https://img.shields.io/badge/Platform-Linux-2ee5ff?style=flat-square&logo=linux&logoColor=white" alt="Linux" />
    <img src="https://img.shields.io/badge/Display-Wayland%20优先%20%7C%20X11%20兼容回退-6c5cff?style=flat-square" alt="Wayland 优先" />
    <img src="https://img.shields.io/badge/Renderer-OpenGL%203.3%20原生%204K-1bf5b5?style=flat-square" alt="OpenGL 3.3 原生 4K" />
    <img src="https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" />
    <img src="https://img.shields.io/badge/License-MITNC--1.0-d868ff?style=flat-square" alt="License: MITNC-1.0" />
  </p>
</div>

---

## 项目简介

**VoltPulse（超能充能）** 参考旗舰智能手机的超级快充视觉体验，为 Linux 笔记本与桌面设备带来全屏、硬件加速的 60 FPS 充电特效。当外部电源（AC 适配器或 USB-C PD 快充）接入时，软件自动在全屏顶层平滑淡入能量流动动画，实时展示电量百分比、估算充电功率，并在中心圆环主体下方呈现极具辨识度的**可自定义中英双语文案**：

> **你们的台式机可以快速充电吗**  
> *Can your desktop PC fast-charge?*

项目以 **Wayland 主流桌面体验优先**（通过 `GtkLayerShell` 实现真正覆盖面板与 Dock 的系统级全屏顶层遮罩），搭载 **OpenGL 3.3 原生 4K / HiDPI GLSL 着色器**，后台常驻近零空闲开销，自带深色 GTK 设置界面、应用启动图标与顶部菜单栏常驻托盘，同时提供 X11 作为兼容回退方案。

---

## 主题视觉预览

内置三套实时 GLSL / Cairo 动画主题（硬件渲染支持最高 4K `3840×2160` 及以上原生设备像素）：

| 液态星云 · HyperFluid *（默认）* | 翡翠液态 · Liquid Emerald | 星云超导 · Nebula Conduit |
| :---: | :---: | :---: |
| ![液态星云](docs/previews/hyper_fluid.png) | ![翡翠液态](docs/previews/emerald_liquid.png) | ![星云超导](docs/previews/nebula_conduit.png) |
| 融合有机谐波液态发光环 + 底部流光导轨与上升能量液滴 | 致敬经典荧光翡翠液态环 + 底部波动液池与浮升液滴 | 对称多层光子导轨 + 蓝紫品红霓虹同心光环 |

---

## 核心特性

- **原生 4K / HiDPI GPU 渲染**：采用 OpenGL 3.30 解析 SDF 片段着色器，直接按显示器真实物理像素绘制发光环、流光导轨与平滑融合液滴；电量数字与双语文案通过 `PangoCairo` 按原生像素密度 + 灰度抗锯齿渲染叠合。支持 **超清 4K / 高清 1080p / 兼容节能 720p** 三档清晰度，并支持无硬件加速下的 Cairo 自动回退。
- **环下中英双语文案自由定制**：在图形化设置界面中可自由修改中文与英文文案、独立开关单行显示、调整字号、一键切换 4 组内置趣味预设或恢复默认；修改自动保存至 `~/.config/voltpulse/config.json` 并即时生效。
- **兼容充电阈值的可靠电源监听**：通过 Linux 内核 `AF_NETLINK`（`NETLINK_KOBJECT_UEVENT`）事件驱动监听外接电源（含低频 sysfs 兜底与 300 ms USB-C PD 握手防抖）。即使笔记本因开启充电阈值保护导致电池状态显示 `Not charging`，依然能依据 AC / USB-C 供电节点准确触发。
- **完整桌面与应用生态集成**：
  - 专属 SVG + 多尺寸 PNG 应用图标与 `.desktop` 启动器，支持右键快捷动作（*立即预览充电动画* / *打开设置*）。
  - 菜单栏 / 系统托盘常驻（依次兼容 `AyatanaAppIndicator3` → `AppIndicator3` → 纯 `Gio.DBus` `StatusNotifierItem` / `dbusmenu`），实时展示电量与功率，一键预览、切换主题、开关开机自启或打开设置。
  - 原生支持 `systemd --user` 用户服务与 XDG 登录自启。
- **优雅交互与打断**：支持自定义播放时长（默认 `5.5 秒`，或设为持续显示），拔掉电源立即优雅淡出，也可按 `Esc` / `Space` 或鼠标点击屏幕即时关闭。

---

## 安装方式

### 1. 安装系统依赖

仅依赖系统原生库（**Python 3.10+**、`PyGObject`、`GTK 3`、`pycairo`、`PangoCairo`），无需安装任何额外 pip 包。强烈建议同时安装第二行的 `gtk-layer-shell`（Wayland 顶层全屏覆盖）和 `libayatana-appindicator`（菜单栏常驻托盘）：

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

> 提示：为获得最佳中文字体渲染效果，建议安装 `Noto Sans CJK SC` 字体。

### 2. 一键安装

**从源码仓库安装：**

```bash
git clone https://github.com/WK0n9/SuperChargingAnimeForDesktop.git
cd SuperChargingAnimeForDesktop
bash scripts/install.sh
```

**从发行压缩包安装（`voltpulse-1.0.0-linux.tar.gz`）：**

```bash
tar -xzf voltpulse-1.0.0-linux.tar.gz
cd voltpulse-1.0.0-linux
bash scripts/install.sh
```

安装脚本会自动完成依赖预检、程序落盘（`~/.local/share/voltpulse`）、命令软链（`~/.local/bin/voltpulse-app`）、hicolor 应用与托盘图标注册、`.desktop` 快捷方式、`systemd --user` 服务与 XDG 自启配置，并在当前图形会话中立即拉起后台守护进程与菜单栏托盘图标。

### 3. 卸载

```bash
bash scripts/uninstall.sh
```

移除程序、图标、桌面入口与服务文件，同时保留用户个人配置 `~/.config/voltpulse/config.json`。

---

## 日常使用与命令行

安装后可直接从应用启动器打开 **超能充能 (VoltPulse)**、点击顶部菜单栏闪电圆环托盘图标，或在终端使用：

```bash
voltpulse-app settings                        # 打开图形化设置窗口
voltpulse-app preview                         # 全屏预览当前主题动画
voltpulse-app preview --theme emerald_liquid  # 指定主题全屏预览
voltpulse-app preview --stats                 # 播放并实时输出渲染后端与 FPS 诊断
voltpulse-app test-plug                       # 使用示例读数模拟接通电源
voltpulse-app status                          # 查看守护进程、实时电源与渲染状态（支持 --json）
voltpulse-app autostart --enable              # 开启登录自启（--disable 关闭）
voltpulse-app reload                          # 重新加载手动编辑的配置文件
voltpulse-app quit                            # 停止后台守护进程
```

---

## 当前测试结果与兼容性说明

### 实机桌面环境测试

| 桌面环境 | 显示协议 / 渲染后端 | 测试硬件 | 测试结果与说明 |
| :--- | :--- | :--- | :--- |
| **COSMIC Desktop** *（主力推荐）* | Wayland（`GtkLayerShell` + `gtk-glarea` OpenGL 3.3） | 原生 4K / HiDPI | **表现极佳** — 顶层全屏完美覆盖面板，原生 4K GLSL 光效与双语字体锐利清晰，60 FPS 流畅丝滑；托盘常驻、应用图标与电源事件触发均已验证通过。 |
| **XFCE (`xfwm4`)** *（兼容回退）* | X11（独立连接 `x11-glx` 直出） | Intel UHD Graphics 620 (KBL GT2), 1920×1080 | **可用 / 兼容模式** — 稳态可达 **60 FPS（每帧提交约 0.3~0.7 ms）**，但在 `xfwm4` 合成器开启时单次播放期间仍会出现一次约 1 秒的固定掉帧波动（~26–38 FPS）。当前项目以 Wayland 为主流方案，X11 作为回退兼容模式保留。 |
| **无头 / 软件渲染回退** | EGL `llvmpipe` / Cairo 矢量回退 | CPU 软渲染 | **已验证** — 持续负载下自动平滑降低能量层分辨率以保帧率，同时保持前景字体原生清晰度；三套主题 3840×2160 离屏渲染均已校验。 |

### 自动化单元测试

```bash
python3 -m unittest discover -s tests -v
```

- **测试结果**：**39 / 39 项单元测试全部通过**（`Ran 39 tests in ~0.7s — OK`）
- **覆盖模块**：
  - `tests/test_config.py`：默认配置、参数边界校验、损坏文件容错与原子化 XDG 持久化。
  - `tests/test_power.py`：多供电节点聚合、充电阈值保护判定、功率估算、Netlink uevent 过滤与 300 ms PD 防抖。
  - `tests/test_shaders.py`：物理像素分辨率计算、无头 EGL OpenGL 3.30 三套主题着色器编译链接与渲染、缩放 FBO 路径。
  - `tests/test_themes_render.py`：Cairo 回退渲染、多档功率状态徽章、双语文案开关与多尺寸几何布局。
  - `tests/test_tray.py`：`StatusNotifierItem` + `dbusmenu` 协议序列化、网络序 ARGB 图标打包、实时更新与无宿主安全降级。
  - `tests/test_render_stats.py`：X11 32-bit ARGB / 24-bit RGB 视觉匹配、回退切换、软件自适应降采样、VBlank/MSC 节拍与 `--stats` IPC 诊断。

---

## 目录结构与构建分发包

```text
SuperChargingAnimeForDesktop/
├── assets/icons/           # 专属 SVG 与多尺寸 PNG 应用及托盘图标
├── docs/
│   ├── DESIGN_SPEC.md      # 视觉设计与技术架构规范
│   └── previews/           # 用于 README 展示的三套主题精选预览图
├── scripts/
│   ├── install.sh          # 用户级一键安装脚本（含依赖预检、图标、桌面入口与服务）
│   ├── uninstall.sh        # 干净卸载脚本
│   ├── build_release.sh    # 打包生成 dist/voltpulse-1.0.0-linux.tar.gz
│   └── render_previews.py  # 离屏预览图渲染工具（支持 --size 3840x2160）
├── tests/                  # 39 项自动化单元测试
├── voltpulse/
│   ├── themes/             # 三套主题及共享排版模块
│   ├── shaders.py          # OpenGL 3.30 GLSL 解析 SDF 着色器
│   ├── presenter.py        # GPU 合成器与原生 DPI PangoCairo 前景纹理缓存
│   ├── overlay.py          # Wayland GtkLayerShell 与 X11 全屏覆盖层管理
│   ├── x11_gl.py           # X11 原生 GLX 兼容回退后端
│   ├── power.py            # Netlink uevent + sysfs 电源监听与状态机
│   ├── tray.py             # AyatanaAppIndicator / AppIndicator / Gio.DBus SNI 托盘
│   ├── settings_ui.py      # 深色 GTK 3 图形化设置窗口
│   ├── daemon.py / ipc.py  # 后台守护进程与 Unix Socket 单实例 IPC
│   └── cli.py / config.py / autostart.py / icons.py / render_stats.py
├── voltpulse-app           # 统一命令行启动入口
├── LICENSE                 # MITNC-1.0 许可协议
├── README.md               # 英文文档
└── README.zh-CN.md         # 简体中文文档
```

构建可分享给其他 Linux 用户的自包含发行压缩包：

```bash
bash scripts/build_release.sh
# 输出：dist/voltpulse-1.0.0-linux.tar.gz
```

---

## 许可协议

本项目采用 **MIT + NO CLAUDE License（MITNC-1.0）** 许可协议（SPDX 标识：`LicenseRef-MITNC-1.0`）。

- 对普通公众与开发者授予标准 MIT 级别的宽松使用、复制、修改、合并、发布、分发、再许可与商业使用权限。
- 明确保留文本与数据挖掘（TDM）权利，并排除 Anthropic, PBC、其关联方、代表其行事的人员及其运营或委托运营的自动化系统/模型（如 Claude、Claude Code、ClaudeBot 等）获取本协议下的任何授权。
- 注：因协议排除了特定实体，MITNC-1.0 属于 **Source-Available（源码可用）** 协议而非 OSI 认证的标准开源协议。完整条款请查阅 [LICENSE](LICENSE)。
