#!/usr/bin/env bash
# VoltPulse 用户级安装脚本：复制包与启动器、安装服务与设置入口、启用 XDG autostart。
# 不需要 root；所有路径遵循 XDG 规范。使用 `bash scripts/install.sh` 或直接运行。
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
SRC_ROOT=$(cd -- "$SCRIPT_DIR/.." && pwd)

die() { printf '错误：%s\n' "$*" >&2; exit 1; }
warn() { printf '提示：%s\n' "$*" >&2; }

dependency_help() {
  cat >&2 <<'EOF'
Arch / CachyOS
  sudo pacman -S python python-gobject python-cairo gtk3 pango
  sudo pacman -S gtk-layer-shell libayatana-appindicator
Ubuntu / Debian
  sudo apt install python3 python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-3.0 gir1.2-pango-1.0
  sudo apt install gir1.2-gtklayershell-0.1 gir1.2-ayatanaappindicator3-0.1
Fedora
  sudo dnf install python3 python3-gobject python3-cairo gtk3 pango
  sudo dnf install gtk-layer-shell libayatana-appindicator-gtk3
每组选项中的第二条命令用于可选的 Wayland 图层外壳和托盘支持。
EOF
}

if ! command -v python3 >/dev/null 2>&1; then
  dependency_help
  die "需要 Python 3.10 或更新版"
fi
if ! dependency_status=$(python3 - <<'PYDEP'
import sys
if sys.version_info < (3, 10):
    raise SystemExit("Requires Python 3.10+")
import cairo
import gi
gi.require_foreign("cairo")
gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, PangoCairo

def available(namespace, version):
    try:
        gi.require_version(namespace, version)
        return True
    except ValueError:
        return False

if not available("GtkLayerShell", "0.1"):
    print("GtkLayerShell")
if not any(available(namespace, "0.1") for namespace in ("AyatanaAppIndicator3", "AppIndicator3")):
    print("AyatanaAppIndicator3")
PYDEP
); then
  dependency_help
  die "未满足 Python / PyGObject / GTK 3 / Cairo / PangoCairo 运行依赖"
fi
if [ -n "$dependency_status" ]; then
  warn "可选组件未安装：${dependency_status//$'\n'/、}。VoltPulse 仍可使用兼容路径。"
  dependency_help
fi

[ -n "${HOME:-}" ] || die "HOME 未设置"

if [ -n "${XDG_DATA_HOME:-}" ] && [[ "$XDG_DATA_HOME" != /* ]]; then
  warn "XDG_DATA_HOME 不是绝对路径，按 XDG 规范忽略并使用默认值"
  DATA_HOME="$HOME/.local/share"
else
  DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
fi
if [ -n "${XDG_CONFIG_HOME:-}" ] && [[ "$XDG_CONFIG_HOME" != /* ]]; then
  warn "XDG_CONFIG_HOME 不是绝对路径，按 XDG 规范忽略并使用默认值"
  CONFIG_HOME="$HOME/.config"
else
  CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
fi
# 让被调用的启动器（autostart --enable）看到与安装脚本一致的路径
export XDG_DATA_HOME="$DATA_HOME"
export XDG_CONFIG_HOME="$CONFIG_HOME"

INSTALL_DIR="$DATA_HOME/voltpulse"
LAUNCHER="$INSTALL_DIR/voltpulse-app"
LINK="$HOME/.local/bin/voltpulse-app"
DESKTOP_FILE="$DATA_HOME/applications/voltpulse.desktop"
SERVICE_FILE="$CONFIG_HOME/systemd/user/voltpulse.service"
AUTOSTART_FILE="$CONFIG_HOME/autostart/voltpulse.desktop"
ICONS="$SRC_ROOT/assets/icons"
HICOLOR="$DATA_HOME/icons/hicolor"

[ -d "$SRC_ROOT/voltpulse" ] || die "找不到源代码包：$SRC_ROOT/voltpulse（请在仓库内运行 scripts/install.sh）"
[ -f "$SRC_ROOT/voltpulse-app" ] || die "找不到启动脚本：$SRC_ROOT/voltpulse-app"
for icon in voltpulse.svg voltpulse-tray.svg voltpulse-tray-symbolic.svg \
    png/voltpulse-{48,128,256,512}.png png/voltpulse-tray-64.png; do
  [ -f "$ICONS/$icon" ] || die "找不到应用图标：$ICONS/$icon"
done
UPGRADE=0
if [ -f "$LAUNCHER" ]; then
  UPGRADE=1
fi
if [ -e "$LINK" ] && [ ! -L "$LINK" ]; then
  die "$LINK 已存在，请先将原文件移到其他位置"
fi
if [ -L "$LINK" ] && [ "$(readlink -- "$LINK")" != "$LAUNCHER" ]; then
  die "$LINK 指向另一个启动器，请先移除旧链接"
fi

desktop_exec_quote() {
  local s
  s=$(printf '%s' "$1" | sed -e 's/%/%%/g' -e 's/\\/\\\\/g' -e 's/"/\\"/g' -e 's/`/\\`/g' -e 's/\$/\\$/g')
  s=$(printf '%s' "$s" | sed -e 's/\\/\\\\/g')
  printf '"%s"' "$s"
}
systemd_exec_quote() {
  local s
  s=$(printf '%s' "$1" | sed -e 's/%/%%/g' -e 's/\\/\\\\/g' -e 's/"/\\"/g' -e 's/\$/$$/g')
  printf '"%s"' "$s"
}
has_user_systemd() {
  command -v systemctl >/dev/null 2>&1 || return 1
  systemctl --user show-environment >/dev/null 2>&1
}

# 1) 复制 voltpulse 包与启动脚本到数据目录（先复制到临时目录，再替换旧版本）
mkdir -p -- "$DATA_HOME" "$DATA_HOME/applications" "$CONFIG_HOME/systemd/user" \
  "$CONFIG_HOME/autostart" "$HOME/.local/bin" "$INSTALL_DIR"
TMP_DIR=$(mktemp -d "$DATA_HOME/.voltpulse-install.XXXXXX")
trap 'rm -rf -- "$TMP_DIR"' EXIT
mkdir -p -- "$TMP_DIR/voltpulse/themes" "$TMP_DIR/assets"
cp -- "$SRC_ROOT"/voltpulse/*.py "$TMP_DIR/voltpulse/"
cp -- "$SRC_ROOT"/voltpulse/themes/*.py "$TMP_DIR/voltpulse/themes/"
cp -- "$SRC_ROOT/voltpulse-app" "$TMP_DIR/voltpulse-app"
cp -R -- "$ICONS" "$TMP_DIR/assets/icons"
chmod 755 -- "$TMP_DIR/voltpulse-app"
rm -rf -- "$INSTALL_DIR/voltpulse"
mv -- "$TMP_DIR/voltpulse" "$INSTALL_DIR/voltpulse"
mv -f -- "$TMP_DIR/voltpulse-app" "$INSTALL_DIR/voltpulse-app"
chmod 755 -- "$INSTALL_DIR/voltpulse-app"
mkdir -p -- "$INSTALL_DIR/assets"
rm -rf -- "$INSTALL_DIR/assets/icons"
mv -- "$TMP_DIR/assets/icons" "$INSTALL_DIR/assets/icons"

install -Dm 644 "$ICONS/voltpulse.svg" "$HICOLOR/scalable/apps/voltpulse.svg"
for size in 48 128 256 512; do
  install -Dm 644 "$ICONS/png/voltpulse-$size.png" "$HICOLOR/${size}x${size}/apps/voltpulse.png"
done
for name in voltpulse-tray voltpulse-tray-symbolic; do
  install -Dm 644 "$ICONS/$name.svg" "$HICOLOR/scalable/status/$name.svg"
done
install -Dm 644 "$ICONS/png/voltpulse-tray-64.png" "$HICOLOR/64x64/status/voltpulse-tray.png"

# 2) ~/.local/bin/voltpulse-app 符号链接（启动器 resolve() 自身可定位包）
ln -sfn -- "$LAUNCHER" "$LINK"

# 3) 设置入口 .desktop（Exec 为安装启动器绝对路径 + settings）
{
  printf '[Desktop Entry]\n'
  printf 'Type=Application\n'
  printf 'Name=VoltPulse\n'
  printf 'Name[zh_CN]=超能充能 (VoltPulse)\n'
  printf 'Comment=Configure VoltPulse charging animation\n'
  printf 'Comment[zh_CN]=配置 VoltPulse 充电动画\n'
  printf 'Exec=%s settings\n' "$(desktop_exec_quote "$LAUNCHER")"
  printf 'Icon=voltpulse\nStartupWMClass=voltpulse\nActions=preview;settings;\n'
  printf 'Terminal=false\n'
  printf 'Categories=Settings;\n'
  printf 'StartupNotify=false\n'
  printf '\n[Desktop Action preview]\nName=Preview Charging Animation\n'
  printf 'Name[zh_CN]=立即预览充电动画\nExec=%s preview\n' "$(desktop_exec_quote "$LAUNCHER")"
  printf '\n[Desktop Action settings]\nName=Open Settings\n'
  printf 'Name[zh_CN]=打开设置\nExec=%s settings\n' "$(desktop_exec_quote "$LAUNCHER")"
} > "$DESKTOP_FILE"
if command -v gtk-update-icon-cache >/dev/null; then
  gtk-update-icon-cache --force --ignore-theme-index "$HICOLOR" || warn "图标缓存刷新失败"
fi
if command -v update-desktop-database >/dev/null; then
  update-desktop-database "$DATA_HOME/applications" || warn "应用启动器缓存刷新失败"
fi

# 4) systemd 用户服务（只安装 unit 文件；无 [Install]，不 systemctl enable）
{
  printf '[Unit]\n'
  printf 'Description=VoltPulse charging animation daemon\n'
  printf '\n[Service]\n'
  printf 'Type=simple\n'
  printf 'ExecStart=%s daemon\n' "$(systemd_exec_quote "$LAUNCHER")"
  printf 'Restart=on-failure\n'
  printf 'RestartSec=3\n'
} > "$SERVICE_FILE"

# 5) 由启动器生成 XDG autostart 条目，保留现有安装的自启开关。
if [ "$UPGRADE" -eq 0 ]; then
  "$LAUNCHER" autostart --enable
fi

# 6) 图形会话中启动新版本。自启开关决定下次登录行为。
GRAPHICAL=0
if [ -n "${WAYLAND_DISPLAY:-}" ] || [ -n "${DISPLAY:-}" ]; then
  GRAPHICAL=1
fi
if has_user_systemd; then
  systemctl --user daemon-reload || warn "systemctl --user daemon-reload 失败"
  if systemctl --user is-active --quiet voltpulse.service 2>/dev/null; then
    if [ "$GRAPHICAL" -eq 1 ]; then
      systemctl --user stop voltpulse.service || warn "无法停止正在运行的 VoltPulse 服务"
    else
      systemctl --user restart voltpulse.service || warn "无法重启 VoltPulse 服务"
    fi
  fi
fi
if [ "$GRAPHICAL" -eq 1 ]; then
  "$LAUNCHER" quit || warn "无法通知正在运行的 VoltPulse 退出"
  for attempt in {1..15}; do
    "$LAUNCHER" status --json | grep -q '"daemon": true' || break
    sleep 0.08
  done
  "$LAUNCHER" autostart --launch --now || warn "当前会话启动失败，请运行 $LAUNCHER daemon"
fi

printf 'VoltPulse 已安装：\n'
printf '  包目录：%s\n' "$INSTALL_DIR"
printf '  启动器：%s\n' "$LAUNCHER"
printf '  命令链接：%s\n' "$LINK"
printf '  设置入口：%s\n' "$DESKTOP_FILE"
printf '  服务文件：%s\n' "$SERVICE_FILE"
printf '  自启条目：%s\n' "$AUTOSTART_FILE"
printf '运行 "%s status" 查看状态。\n' "$LAUNCHER"
