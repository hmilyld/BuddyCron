#!/usr/bin/env bash
# 安装 systemd user timer。可重复执行。
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

mkdir -p "$UNIT_DIR"
for unit in buddycron-daily buddycron-poll; do
  for ext in service timer; do
    sed "s|%h/Codespace/BuddyCron|$ROOT|g" "deploy/$unit.$ext" > "$UNIT_DIR/$unit.$ext"
  done
done

# Web 服务只安装单元，不自动启用：同一台机器可能已经在跑 Docker 版，
# 两边都监听同一个端口会起不来。要用手动 enable。
sed "s|%h/Codespace/BuddyCron|$ROOT|g" deploy/buddycron-web.service > "$UNIT_DIR/buddycron-web.service"

systemctl --user daemon-reload
systemctl --user enable --now buddycron-daily.timer buddycron-poll.timer

echo "已安装："
systemctl --user list-timers buddycron-daily.timer buddycron-poll.timer --no-pager
echo
echo "Web 服务单元已安装（未启用）。不用 Docker 时："
echo "  systemctl --user enable --now buddycron-web.service"
echo
echo "看日志：journalctl --user -u buddycron-daily -n 50 --no-pager"
echo "卸载：  systemctl --user disable --now buddycron-daily.timer buddycron-poll.timer buddycron-web.service"
