#!/usr/bin/env bash
# Runs the workflow in a real n8n (Docker) against a support agent already listening on localhost:8000.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
image="${N8N_IMAGE:-docker.n8n.io/n8nio/n8n:latest}"
docker volume create n8n_test_data >/dev/null
n8n() { docker run --rm --network host -v n8n_test_data:/home/node/.n8n -v "$here":/files "$image" "$@"; }

n8n import:workflow --input=/files/support-triage.json
n8n publish:workflow --id=SupportTriage001
docker run -d --name n8n_test --network host -v n8n_test_data:/home/node/.n8n "$image" start >/dev/null
trap 'echo "--- n8n log ---"; docker logs --tail 60 n8n_test 2>&1' ERR
for i in $(seq 1 60); do curl -sf localhost:5678/healthz >/dev/null && break; sleep 2; done

ask() {   # retries while n8n is still registering the published workflow's webhook
  local code
  for i in $(seq 1 30); do
    code=$(curl -s -o /tmp/n8n_reply.json -w '%{http_code}' -X POST localhost:5678/webhook/support-message \
      -H 'content-type: application/json' -d "$1")
    [ "$code" = 200 ] && { cat /tmp/n8n_reply.json; return 0; }
    sleep 2
  done
  echo "webhook answered HTTP $code: $(cat /tmp/n8n_reply.json)" >&2
  return 1
}

answered=$(ask '{"from": "maya.chen@example.com", "subject": "Where is my order?", "text": "Order SL-10482, my email is maya.chen@example.com"}')
echo "$answered"
echo "$answered" | grep -q '"needs_person":false'
echo "$answered" | grep -q 'UPS'

person=$(ask '{"from": "omar.farooq@example.com", "subject": "Help", "text": "I want to talk to a person"}')
echo "$person"
echo "$person" | grep -q '"needs_person":true'
echo "n8n workflow OK"
