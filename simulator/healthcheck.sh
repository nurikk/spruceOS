#!/bin/sh
set -eu

curl --fail --silent http://localhost:6080/vnc.html >/dev/null
supervisorctl -c /etc/supervisor/supervisord.conf status principal | grep -q '^principal[[:space:]]*RUNNING'

if pgrep -f 'mainui.py.*-device TG4040_SIMULATOR' >/dev/null; then
	exit 0
fi

active=/tmp/spruce-launch/active.json
pid_state=/tmp/spruce-launch/active-pid.json
helper=/mnt/SDCARD/App/PyUI/main-ui/utils/launch_request.py
[ -f "$active" ] && [ -f "$pid_state" ]
runuser -u simulator -- env PYUI_SIMULATOR=1 /usr/bin/python3 "$helper" validate "$active" >/dev/null
request_id="$(jq -r '.request_id // empty' "$active")"
pid="$(jq -r '.pid // empty' "$pid_state")"
pid_request_id="$(jq -r '.request_id // empty' "$pid_state")"
[ -n "$pid" ] && [ "$request_id" = "$pid_request_id" ] && kill -0 "$pid" 2>/dev/null
