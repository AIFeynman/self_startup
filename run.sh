#!/usr/bin/env bash
# 启动本地学习平台：http://127.0.0.1:8780
#   ./run.sh                前台运行
#   ./run.sh -d             后台常驻（日志 cache/logs/server.log，满 20MB 轮转留 5 份），关掉终端 / 会话也不会停
#   ./run.sh stop           停止后台服务（开了自启的，下次开机仍会自动起来）
#   ./run.sh autostart      开机 / 登录自动启动，崩溃自动拉起（launchd，~/Library/LaunchAgents/com.self-startup.server.plist）
#   ./run.sh autostart off  关掉开机自启
# 改动自动生效：web/ 改了页面自动刷新；app/ 改了等后台任务和对话都结束后自动重启（不会杀任务）。
cd "$(dirname "$0")"
PORT="${PORT:-8780}"
LABEL=com.self-startup.server
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"
running() { lsof -nP -iTCP:"${PORT}" -sTCP:LISTEN >/dev/null 2>&1; }
loaded() { launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; }
stop_all() {
  pkill -f "app.supervisor" && echo "已停止" || echo "没有在运行的 supervisor"
  sleep 1; running && kill $(lsof -tiTCP:"${PORT}" -sTCP:LISTEN) 2>/dev/null
  return 0
}
wait_up() {
  for _ in $(seq 1 60); do running && { echo "已启动：http://127.0.0.1:${PORT}"; return 0; }; sleep 1; done
  echo "60 秒内没起来，看 cache/logs/server.log"; return 1
}
case "$1" in
  stop)
    stop_all
    exit 0 ;;
  autostart)
    if [ "$2" = "off" ]; then
      loaded && launchctl bootout "$DOMAIN/$LABEL"
      rm -f "$PLIST"; echo "已关闭开机自启"; exit 0
    fi
    mkdir -p cache/logs "$(dirname "$PLIST")"
    cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>Label</key><string>$LABEL</string>
	<key>ProgramArguments</key>
	<array>
		<string>$(command -v uv)</string><string>run</string><string>python</string><string>-m</string><string>app.supervisor</string>
	</array>
	<key>WorkingDirectory</key><string>$PWD</string>
	<key>EnvironmentVariables</key>
	<dict>
		<key>PATH</key><string>$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
		<key>PORT</key><string>$PORT</string>
		<key>SERVER_LOG</key><string>$PWD/cache/logs/server.log</string>
	</dict>
	<key>RunAtLoad</key><true/>
	<key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
	<key>ThrottleInterval</key><integer>30</integer>
	<key>AbandonProcessGroup</key><true/>
	<key>StandardOutPath</key><string>$PWD/cache/logs/supervisor.out</string>
	<key>StandardErrorPath</key><string>$PWD/cache/logs/supervisor.out</string>
</dict>
</plist>
EOF
    loaded && launchctl bootout "$DOMAIN/$LABEL"
    stop_all
    launchctl bootstrap "$DOMAIN" "$PLIST"
    echo "已开启开机自启（$PLIST）"
    wait_up; exit $? ;;
  -d)
    shift
    if running; then echo "已在运行：http://127.0.0.1:${PORT}"; exit 0; fi
    if [ -f "$PLIST" ]; then
      if loaded; then launchctl kickstart "$DOMAIN/$LABEL"; else launchctl bootstrap "$DOMAIN" "$PLIST"; fi
      wait_up; exit $?
    fi
    mkdir -p cache/logs
    SERVER_LOG=cache/logs/server.log nohup uv run python -m app.supervisor "$@" >> cache/logs/supervisor.out 2>&1 < /dev/null &
    echo "后台启动：http://127.0.0.1:${PORT}（日志 cache/logs/server.log）"
    exit 0 ;;
esac
exec uv run python -m app.supervisor "$@"
