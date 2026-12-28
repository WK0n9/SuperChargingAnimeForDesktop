# VoltPulse (超能充能) — Linux 全屏充电动画特效软件设计规范

> 设计与文案编纂：Gemini（总控 / 产品与视觉设计）
> 实施与架构开发：GPT (`codex`) 主导，可按需通过 Agent HUD 调度 DeepSeek V4.1 Flash (`deepseek-account/deepseek-flash`) 作为力工协作。

---

## 1. 产品定位与核心目标

为 Linux 桌面（优先完美适配 Wayland / COSMIC，同时兼容 X11、GNOME、KDE、Hyprland、Sway）打造一款媲美旗舰智能手机充电特效的**全屏充电动画软件**。

当外部电源（AC 适配器或 USB-C PD 快充）接入时，软件自动在全屏顶层平滑弹出流畅的 60 FPS 能量流动动画，并在中心环下方展示极具辨识度的**可自定义中英双语趣味文案**。

---

## 2. 默认文案与双语交互规范（由 Gemini 编纂）

### 2.1 默认主文案（中心圆环动画下方）
- **默认中文文案**：`你们的台式机可以快速充电吗`
- **默认英文文案**：`Can your desktop PC fast-charge?`

### 2.2 内置快捷预设文案（供用户在设置界面一键切换，亦可完全自由编辑）
| 预设名称 | 中文文案 | 英文文案 |
| :--- | :--- | :--- |
| 默认 · 灵魂发问 | `你们的台式机可以快速充电吗` | `Can your desktop PC fast-charge?` |
| 旗舰 · 超级快充 | `超级快充已接入 · 能量注入中` | `HyperCharge Engaged · Energy Flowing` |
| 赛博 · 性能满血 | `电量满血，效率起飞` | `Power Surging · Ready for Takeoff` |
| 幽默 · 灵魂补能 | `别慌，正在给灵魂充电` | `Hold On · Recharging the Soul` |

### 2.3 动态状态徽章（圆环内部下方小字）
根据实时功率与供电状态自动匹配：
- 功率 ≥ 45W：`超级快充 · {W}W` / `HYPER CHARGE · {W}W`
- 功率 18W ~ 44W：`快速充电 · {W}W` / `FAST CHARGE · {W}W`
- 功率 < 18W 且充电中：`正在充电 · {W}W` / `CHARGING · {W}W`
- 电池已满 / 充电阈值保护（如 96% `Not charging` 但外接电源在线）：`超级充电 · 已接通电源` / `AC POWER CONNECTED`

---

## 3. 视觉与动画特效设计（融合双参考图 + 3 套旗舰主题）

所有渲染均采用矢量路径 + 渐变 + `CAIRO_OPERATOR_ADD` 辉光叠加 + `PangoCairo` 抗锯齿排版，确保 HiDPI 清晰度与 60 FPS 丝滑帧率，严禁使用慢速的逐像素 Python 循环。

### 主题 1：`hyper_fluid` —— 「液态星云 · HyperFluid」（默认主题）
融合参考图一（液态有机能量环 + 上升液滴）与参考图二（底部流光导轨 + 蓝紫同心光环）：
1. **背景遮罩**：平滑缓入深空暗色半透明渐晕（默认透明度 `0.88`，设置中可在 `0.50 ~ 1.00` 纯黑 OLED 间调节）。
2. **底部能量导轨与上升粒子**：
   - 从屏幕底部中心向上延伸出 5~7 条纤细对称流光导轨，在接近圆环底部时优雅向外分叉并贴合主环外缘。
   - 导轨内有高速上升的光子流光条（cyan -> electric violet），同时有液态能量光球从底部能量池周期性脱离、拉长、加速上升并汇入主环，汇入瞬间触发主环微弱涟漪扩散。
3. **中心主环**：
   - 内层：由低阶傅里叶谐波调制的有机呼吸液态环 $R(\theta, t) = R_0 + \sum_{k=2}^{5} A_k \sin(k\theta + \omega_k t + \phi_k)$，带有青翠→电光蓝→霓虹紫流转渐变、多层 `OPERATOR_ADD` 柔光晕及高速旋转的彗星高光弧。
   - 外层：2~3 圈纤细同心霓虹回声环，随能量注入做轻微缩放呼吸。
4. **中心读数**：
   - 矢量绘制发光闪电图标（不依赖系统 Emoji 字体）。
   - 超大纤细数字电量百分比（如 `96%`，带平滑滚动入场动画，百分号采用精致上标或右下标）。
   - 状态徽章（如 `超级快充 · 65W`）。
5. **环下中英双语自定义文案**：
   - 位于中心主环正下方恰当视觉留白处（约 `center_y + ring_radius * 1.42`），文字背后带柔和深色径向羽化底衬（确保在底部导轨上方依然 100% 清晰可读，绝不互相干扰！）。
   - 中文使用清晰无衬线字体（优先 `Noto Sans CJK SC` / `Sans`），字号适中、轻微字距；英文位于中文正下方，字号略小、优雅字距、较低透明度与微弱冷光。

### 主题 2：`emerald_liquid` —— 「翡翠液态 · Liquid Emerald」（致敬参考图一）
- 默认近纯黑 OLED 背景，鲜亮荧光翡翠绿（`#00FF2A` / `#1EF56A`）有机流动粗细变化液态环。
- 底部呈现波动的液态能量池，饱满的翡翠绿液滴不断向上浮升、带轻微缩放与尾迹光晕，融入主环时激起有机变形。
- 中心呈现纯白矢量闪电 + 高对比度优雅电量数字 + 灰色精致小字「超级充电」，主环正下方展现中英双语自定义文案。

### 主题 3：`nebula_conduit` —— 「星云超导 · Nebula Conduit」（致敬参考图二）
- 深邃午夜蓝紫背景（`#05040E`），底部垂直升起多层精准对称的渐变光轨，顺滑弯曲包裹中心圆环形成 3 层极细外轮廓线。
- 主环为高饱和霓虹蓝→紫罗兰→品红（`#387BFF -> #9333EA -> #E879F9`）径向柔光能量环，底部通道内光束高速垂直向上冲刺。
- 中心极简细体数字电量（`35%`），主环正下方居中浮现带微弱蓝紫光晕的中英双语自定义文案。

### 动画生命周期与交互
- **入场（0 ~ 0.45s）**：背景渐显 + 能量柱从底部疾驰升起 + 主环弹性放大（`easeOutBack`）+ 电量数字快速滚动定格 + 双语文案轻盈上浮显现。
- **持续态**：60 FPS 流畅循环，实时刷新电量百分比与估算功率；默认持续 `5.5` 秒（可配置 `2.0s ~ 15.0s` 或 `0` 表示持续显示直到手动关闭）。
- **退场（最后 0.6s）**：主环轻柔收缩淡出，遮罩消散，窗口销毁且后台守护进程保持极低内存/CPU 占用（空闲时 0% 渲染开销）。
- **即时打断**：按 `Esc` / `Space` 或鼠标点击屏幕可立即优雅淡出（可在设置中开关）；拔掉电源时立即淡出。

---

## 4. 技术架构设计（适配本机 Linux + Wayland COSMIC + X11）

### 4.1 经实测确认的本机运行环境
- OS: CachyOS Linux (Arch-based), Wayland (`DESKTOP=COSMIC`)
- Python 3.14, `PyGObject` (`gi`) 已安装
- **GTK 3.24 + `GtkLayerShell 0.1` (`libgtk-layer-shell 0.10.1`) + `cairo` + `PangoCairo` + `GLib` + `dbus` 全部原生可用！**
- 电源节点实测：
  - `/sys/class/power_supply/AC` (`type=Mains`, `online=1`)
  - `/sys/class/power_supply/BAT0` (`type=Battery`, `status=Not charging`, `capacity=96`, `power_now=0`)
  - `/sys/class/power_supply/ucsi-source-psy-USBC000:001` (`type=USB`, `online=0`)
  - `/sys/class/power_supply/ucsi-source-psy-USBC000:002` (`type=USB`, `online=1`, `status=Charging`, `current_now=3000000`, `voltage_now=5000000`)

### 4.2 推荐技术栈
- **语言与 GUI**：纯 **Python 3 + GTK 3 (`PyGObject`) + `GtkLayerShell 0.1` + `pycairo` + `PangoCairo`**（零额外 pip 依赖，直接复用系统原生库，启动极快、易于打包和二次修改）。
- **顶层全屏实现**：
  - Wayland 下若 `GtkLayerShell.is_supported()` 为真：使用 `GtkLayerShell.init_for_window(win)`、`Layer.OVERLAY`、四边 Anchor、`set_exclusive_zone(-1)`（覆盖任务栏/Dock）、`KeyboardMode.ON_DEMAND`（支持 `Esc` 关闭）；支持单屏（主屏）或全显示器同步展示。
  - X11 或不支持 layer-shell 的桌面环境：自动降级为无边框 RGBA 透明全屏置顶窗口（`fullscreen()`, `set_keep_above(True)`, `set_skip_taskbar_hint(True)`）。

### 4.3 电源接入实时监听设计（核心可靠性要求）
- **必须处理的关键现实情况**：许多 Linux 笔记本设置了电池充电阈值（如 80%/96%），插电后 `BAT0/status` 仍显示 `Not charging`，但 `AC/online` 或 `ucsi-source-psy-*/online` 会从 `0` 变为 `1`。
- **多源综合判定**：
  - 扫描 `/sys/class/power_supply/*`，聚合所有非 Battery 电源节点（`Mains` / `USB` / `USB_PD` / `USB_C` 等）的 `online == 1` 状态，结合电池 `Charging` 状态，计算统一的 `external_power_connected: bool`。
  - 仅在 `False -> True` 跃迁时触发充电动画（带 ~300ms 防抖，防止 USB-C PD 握手机制导致连续抖动）；在 `True -> False` 拔电时若动画正在播放则立即淡出。
- **事件驱动机制（低功耗）**：
  - 主通道：Linux `AF_NETLINK` (`NETLINK_KOBJECT_UEVENT`) 监听内核 `SUBSYSTEM=power_supply` uevent（纯 Python `socket` 即可实现，集成进 `GLib.io_add_watch`，零轮询开销！）。
  - 辅通道：低频兜底校验（如每 2 秒检查一次，或当 netlink 不可用时回退至 500ms 轮询），确保任何硬件/容器/沙箱下均可靠触发。
  - 功率读取：优先读取电池 `power_now`（μW -> W）；若为 0 或不存在，尝试读取在线 USB/Mains 节点的 `voltage_now * current_now / 1e12`（μV * μA -> W）；若仍不可得，显示优雅状态文案而不显示 `0W`。

### 4.4 推荐项目目录结构
```text
SuperChargingAnimeForDesktop/
├── docs/
│   └── DESIGN_SPEC.md          # 本设计规范
├── voltpulse/
│   ├── __init__.py
│   ├── config.py               # 配置模型、默认值、~/.config/voltpulse/config.json 持久化与预设文案
│   ├── power.py                # sysfs 解析、功率估算、Netlink uevent + 兜底监听器、防抖状态机
│   ├── themes/
│   │   ├── __init__.py         # 主题注册表与通用缓动/绘图辅助函数
│   │   ├── common.py           # 共享组件：矢量闪电、PangoCairo 电量与环下双语自定义文案渲染
│   │   ├── hyper_fluid.py      # 主题1：液态星云（融合默认）
│   │   ├── emerald_liquid.py   # 主题2：翡翠液态（致敬图1）
│   │   └── nebula_conduit.py   # 主题3：星云超导（致敬图2）
│   ├── overlay.py              # GTK3 + GtkLayerShell 全屏透明动画窗口、60FPS 调度、多屏与退出控制
│   ├── settings_ui.py          # 现代化深色 GTK3 设置面板（编辑中英文案、一键预设、主题切换、实时预览、自启管理）
│   ├── ipc.py                  # Unix domain socket / 单实例通信（preview、reload、open-settings、quit）
│   ├── daemon.py               # 后台守护主循环（监听电源事件 + IPC 命令 + 拉起动画/设置窗口）
│   └── cli.py                  # 统一命令行入口（daemon / preview / settings / status / test-plug）
├── tests/
│   ├── test_config.py
│   ├── test_power.py
│   └── test_themes_render.py   # 离屏 Cairo ImageSurface 渲染冒烟测试（验证3套主题 + 自定义双语文案无异常）
├── scripts/
│   ├── install.sh              # 安装 launcher、.desktop、systemd --user service 与 XDG autostart
│   └── uninstall.sh
├── voltpulse-app               # 可执行入口脚本
└── README.md                   # 中英双语使用与安装文档
```

---

## 5. 功能验收清单

1. **核心触发**：电源接入（`False -> True`）时自动全屏弹出动画；拔出电源时若正在显示则立刻淡出；支持 CLI `voltpulse-app preview` 及设置页按钮随时预览。
2. **自定义双语文案**：
   - 默认在中心圆环主体下方清晰显示 `你们的台式机可以快速充电吗` 与 `Can your desktop PC fast-charge?`。
   - 设置界面支持自由修改中文文案、英文文案、开关单行显示、调整字号、选择内置预设、一键恢复默认，保存后即时生效。
3. **三套高质量动画主题**：`hyper_fluid`（默认）、`emerald_liquid`、`nebula_conduit` 均可在 60 FPS 流畅渲染，且通过离屏 Cairo 渲染生成预览 PNG 验证视觉布局无遮挡、无错位。
4. **桌面集成**：支持 Wayland `GtkLayerShell` 顶层全屏（覆盖面板）及 X11 降级全屏；提供 `.desktop` 快捷方式与 `systemd --user` 后台自启脚本。
5. **自动化测试**：配置持久化、电源状态机/功率计算/防抖、以及 3 套主题离屏渲染单测全部通过。


---

## 6. V2 升级规范：原生 4K 超清渲染、应用图标、菜单栏常驻与分发打包

### 6.1 原生 4K 超清渲染引擎（根治低分辨率模糊）
- **问题根因**：V1 版本中 `presenter.py` 的 `_energy_layer` 将能量图层限制在 `360px` 高度、`EffectsPlane` 限制在 `420px` 高度，在大屏/2K/4K 显示器上双线性放大后明显模糊。
- **核心架构升级**：
  1. **OpenGL 3.3 原生全分辨率 GLSL Fragment Shader（主力路径，`voltpulse/shaders.py` + `voltpulse/presenter.py`）**：
     - 在 `Gtk.GLArea` 中直接按真实硬件像素分辨率（`width * device_scale` × `height * device_scale`，最高支持原生 **4K 3840×2160** 及以上 HiDPI 显示，绝不降采样至 360p/420p！）执行 GLSL 3.30 片段着色器，彻底消除任何分辨率上限与锯齿。
     - 着色器内以纯解析几何 / SDF（有向距离场）渲染全部三套主题：
       - `hyper_fluid`：带蓝噪/哈希防色带抖动的深空渐晕背景 + 傅里叶谐波有机发光主环 + 旋转彗星高光弧 + 3 层极细同心轨道环 + 底部对称流光导轨与高速光子流 + 底部能量波池与上升发光液滴（`smin` 平滑融合）+ 微星尘粒子。
       - `emerald_liquid`：厚实饱满的翡翠荧光绿有机液态主环（带高光脊线与表面张力冲击波纹）+ 底部波动翡翠液池 + 饱满发光上升液滴（与液池及主环平滑融合）。
       - `nebula_conduit`：深邃午夜蓝紫背景 + 精准对称多层底部光轨无缝过渡至 3 层极细同心外轮廓环 + 饱满宽光晕蓝→紫→品红霓虹核心环 + 底部中轴高速冲刺光束。
     - 中心电量数字、矢量闪电、状态徽章与环下中英双语自定义文案继续由 `PangoCairo` 按 **完整原生设备像素分辨率（最高 4K HiDPI）** 渲染并缓存为纹理，在同一 OpenGL 管线中精准叠合。
  2. **Cairo 回退与离屏渲染同步升至原生全分辨率 / 4K**：
     - 移除 `EffectsPlane` 中硬编码的 `height_limit = 420` 强制降采样！
     - 在 `Config` 新增 `quality`（渲染清晰度档位）：
       - `"4k"`（**默认：超清 4K / 原生全分辨率**）：GLSL 按显示器原生 4K / HiDPI 全像素实时渲染；Cairo 路径按原生全分辨率（上限 2160p）渲染。
       - `"high"`（高清 1080p）：若用户希望降低低端核显功耗可选。
       - `"balanced"`（兼容节能 720p）：针对无硬件加速 / `llvmpipe` 虚拟机环境的节能选项。
     - `scripts/render_previews.py` 默认支持 `--size 3840x2160`（真 4K 输出）用于验证 4K 锐度。

### 6.2 自定义高分应用图标与菜单栏/系统托盘常驻
- **应用图标与托盘图标（已由 Gemini 创作落盘）**：
  - `assets/icons/voltpulse.svg`（主启动图标）及多尺寸预导出 PNG：`assets/icons/png/voltpulse-{48,128,256,512}.png`
  - `assets/icons/voltpulse-tray.svg`、`assets/icons/voltpulse-tray-symbolic.svg`、`assets/icons/png/voltpulse-tray-64.png`
  - GTK 设置窗口、预览窗口与 `.desktop` 启动器统一使用 `voltpulse` 图标（运行在未安装仓库目录时也能自动回退加载 `assets/icons/png/voltpulse-256.png`）。
- **菜单栏 / 系统托盘常驻模块（`voltpulse/tray.py`）**：
  - 随守护进程 `voltpulse-app daemon` 自动启动常驻菜单栏（在 `Config` 中提供 `show_tray: bool = True` 并在设置面板支持开关）。
  - **三层兼容实现**，确保跨 COSMIC / KDE / GNOME AppIndicator / Waybar / XFCE 稳定显示：
    1. 优先使用 `AyatanaAppIndicator3`（本机已原生安装），通过 `set_icon_theme_path` 同时兼容已安装目录与仓库开发目录。
    2. 次选 `AppIndicator3`。
    3. 零额外依赖纯 `Gio.DBus` StatusNotifierItem（`org.kde.StatusNotifierItem` + `com.canonical.dbusmenu`）回退，确保其他发行版未安装 `libayatana-appindicator3` 时仍能尝试注册托盘；若桌面无托盘宿主则静默降级不崩溃。
  - **托盘菜单项**：
    - 顶部实时状态只读行（例如 `⚡ 96% · 电源已接通 (15W)` / `🔋 82% · 电池供电`），随电源变化实时更新。
    - `立即预览动画`（触发当前主题全屏预览）
    - `切换主题 ▸` 子菜单（三套主题单选，点击即保存生效）
    - `打开设置...`（拉起或激活设置窗口）
    - `登录时自动启动`（勾选框，实时同步 `autostart` 状态）
    - 分隔线 + `退出 VoltPulse`

### 6.3 面向社区分发的安装与打包体验
- **`scripts/install.sh` 升级**：
  - 启动前做友好依赖预检（Python 3 / PyGObject / GTK 3 / PyCairo / PangoCairo，以及推荐项 `GtkLayerShell` / `AyatanaAppIndicator3`），若缺失则按 Arch / Debian-Ubuntu / Fedora 给出准确一键安装命令。
  - 复制 `voltpulse/`、`assets/icons/` 与 `voltpulse-app` 至 `$XDG_DATA_HOME/voltpulse/`。
  - 安装应用图标至 `$XDG_DATA_HOME/icons/hicolor/{scalable,48x48,128x128,256x256,512x512}/apps/` 及托盘图标至 `hicolor/scalable/status/`（如工具存在则刷新 `gtk-update-icon-cache` 与 `update-desktop-database`）。
  - 安装 `$XDG_DATA_HOME/applications/voltpulse.desktop`（使用 `Icon=voltpulse`、`StartupWMClass=voltpulse`，包含右键快捷动作 `Actions=preview;settings;` —— “立即预览充电动画” / “打开设置”）。
  - 安装 `systemd --user` 服务与 XDG autostart，并在图形会话中自动拉起常驻守护进程与菜单栏托盘图标。
- **`scripts/uninstall.sh` 同步清理**所有新增的图标目录与缓存刷新。
- **一键分发打包脚本（`scripts/build_release.sh`）**：
  - 生成自包含分发压缩包 `dist/voltpulse-1.0.0-linux.tar.gz`，其他 Linux 用户解压后只需运行 `bash scripts/install.sh` 即可拥有完整桌面图标、菜单栏常驻、4K 充电动画与开机自启。
- **`README.md` 升级**：补全多发行版依赖命令、一键安装与分发打包说明、4K GLSL 渲染说明与托盘菜单说明。
