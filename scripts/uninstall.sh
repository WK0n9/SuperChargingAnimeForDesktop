#!/usr/bin/env bash
# VoltPulse 用户级卸载脚本：停服务，autostart --disable，移除桌面入口、服务、包与链接。
# 保留 ${XDG_CONFIG_HOME:-$HOME/.config}/voltpulse/config.json 及同目录配置。
set -euo pipefail

die() { printf '错误：%s\n' "$*" >&2; exit 1; }
warn() { printf '提示：%s\n' "$*" >&2; }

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
# 与安装时一致，让启动器看到同一组 XDG 路径
export XDG_DATA_HOME="$DATA_HOME"
export XDG_CONFIG_HOME="$CONFIG_HOME"

INSTALL_DIR="$DATA_HOME/voltpulse"
LAUNCHER="$INSTALL_DIR/voltpulse-app"
LINK="$HOME/.local/bin/voltpulse-app"
DESKTOP_FILE="$DATA_HOME/applications/voltpulse.desktop"
SERVICE_FILE="$CONFIG_HOME/systemd/user/voltpulse.service"
AUTOSTART_FILE="$CONFIG_HOME/autostart/voltpulse.desktop"
HICOLOR="$DATA_HOME/icons/hicolor"

has_user_systemd() {
  command -v systemctl >/dev/null 2>&1 || return 1
  systemctl --user show-environment >/dev/null 2>&1
}

# 1) 若启动器还在：请求退出（IPC）并让应用关闭自启
if [ -x "$LAUNCHER" ]; then
  "$LAUNCHER" quit >/dev/null 2>&1 || true
  if ! "$LAUNCHER" autostart --disable >/dev/null 2>&1; then
    warn "autostart --disable 未成功，将直接删除自启条目"
  fi
fi
rm -f -- "$AUTOSTART_FILE"

# 2) 停止 systemd 用户服务（存在用户会话时）
if has_user_systemd; then
  systemctl --user stop voltpulse.service >/dev/null 2>&1 || true
fi

# 3) 删除桌面条目、服务文件与安装目录（不触碰 CONFIG_HOME/voltpulse 配置）
rm -f -- "$DESKTOP_FILE" "$SERVICE_FILE" \
  "$HICOLOR/scalable/apps/voltpulse.svg" "$HICOLOR/scalable/status/voltpulse-tray.svg" \
  "$HICOLOR/scalable/status/voltpulse-tray-symbolic.svg" "$HICOLOR/64x64/status/voltpulse-tray.png"
for size in 48 128 256 512; do
  rm -f -- "$HICOLOR/${size}x${size}/apps/voltpulse.png"
done
if [ -d "$HICOLOR" ] && command -v gtk-update-icon-cache >/dev/null; then
  gtk-update-icon-cache --force --ignore-theme-index "$HICOLOR" || warn "图标缓存刷新失败"
fi
if [ -d "$DATA_HOME/applications" ] && command -v update-desktop-database >/dev/null; then
  update-desktop-database "$DATA_HOME/applications" || warn "应用启动器缓存刷新失败"
fi

if [ -L "$LINK" ]; then
  link_target=$(readlink -- "$LINK" 2>/dev/null || true)
  resolved_target=$(readlink -f -- "$LINK" 2>/dev/null || true)
  resolved_launcher=$(readlink -f -- "$LAUNCHER" 2>/dev/null || true)
  if [ "$link_target" = "$LAUNCHER" ] || \
     { [ -n "$resolved_target" ] && [ -n "$resolved_launcher" ] && [ "$resolved_target" = "$resolved_launcher" ]; }; then
    rm -f -- "$LINK"
  else
    warn "保留 $LINK：它不指向本次安装的启动器"
  fi
elif [ -e "$LINK" ]; then
  warn "保留非符号链接文件：$LINK"
fi

rm -rf -- "$INSTALL_DIR"

# 4) 刷新 systemd 用户管理器（存在用户会话时）
if has_user_systemd; then
  systemctl --user daemon-reload >/dev/null 2>&1 || warn "systemctl --user daemon-reload 失败"
fi

printf 'VoltPulse 已卸载。\n'
printf '  配置已保留：%s\n' "$CONFIG_HOME/voltpulse/config.json"
printf '  如不再需要配置，可手动删除：%s\n' "$CONFIG_HOME/voltpulse"
