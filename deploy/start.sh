#!/bin/bash
# Starts the server and the voice worker. If the server stops, so does the container, and the host restarts it.
# The voice worker is restarted on its own: losing voice for a moment shouldn't lose everyone's chats.
set -uo pipefail
uvicorn app.server:app --host 0.0.0.0 --port "$PORT" --proxy-headers --forwarded-allow-ips '*' --no-access-log &
server=$!
while true; do
  MAX_BACKEND_URL="http://127.0.0.1:$PORT/api" python -m app.voice.worker start
  echo "voice worker stopped; starting it again in 5 seconds"
  sleep 5
done &
trap 'kill "$server"' TERM INT  # when this script ends, the container takes the voice worker with it
wait "$server"
exit 1
