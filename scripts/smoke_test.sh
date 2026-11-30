#!/usr/bin/env bash
# Curl checks for /auth, /chat, /ingest and /check-manual against a running
# server (UC-18 final check). Usage: scripts/smoke_test.sh [base_url]
set -euo pipefail

BASE_URL="${1:-http://localhost:8000}"
SESSION_ID=$(python3 -c "import uuid; print(uuid.uuid4())")
DEMO_EMAIL="demo@kaamsaathi.in"
DEMO_PASSWORD="demo1234"
FAILED=0

check() {
  local name="$1" expected="$2" actual="$3"
  if [ "$actual" = "$expected" ]; then
    echo "OK   $name ($actual)"
  else
    echo "FAIL $name (expected $expected, got $actual)"
    FAILED=1
  fi
}

echo "== /auth/login (seeded demo technician) =="
LOGIN_BODY=$(curl -s -X POST "$BASE_URL/auth/login" -H 'Content-Type: application/json' \
  -d "{\"email\":\"$DEMO_EMAIL\",\"password\":\"$DEMO_PASSWORD\"}")
TOKEN=$(echo "$LOGIN_BODY" | python3 -c "import json,sys; print(json.load(sys.stdin).get('token',''))")
[ -n "$TOKEN" ] && check "login returns a token" 0 0 || check "login returns a token" 0 1

echo "== /chat without a token =="
UNAUTH_STATUS=$(curl -s -o /dev/null -w "%{http_code}" -X POST "$BASE_URL/chat" \
  -F "text=E4 aa raha hai" -F "session_id=$SESSION_ID")
check "chat is gated" 401 "$UNAUTH_STATUS"

echo "== /chat =="
CHAT_BODY=$(curl -s -N -X POST "$BASE_URL/chat" -H "Authorization: Bearer $TOKEN" \
  -F "text=Mera split AC E4 error dikha raha hai" -F "session_id=$SESSION_ID")
echo "$CHAT_BODY" | grep -q "^event: meta" && check "chat has meta event" 0 0 || check "chat has meta event" 0 1
echo "$CHAT_BODY" | grep -q "^event: done" && check "chat has done event" 0 0 || check "chat has done event" 0 1

echo "== /check-manual =="
CHECK_STATUS=$(curl -s -o /tmp/smoke_check.json -w "%{http_code}" -X POST "$BASE_URL/check-manual" \
  -H 'Content-Type: application/json' \
  -d '{"company":"demo","claim":"Check the connection of the indoor coil temperature sensor"}')
check "check-manual status" 200 "$CHECK_STATUS"

echo "== /ingest (validation only, no file) =="
INGEST_STATUS=$(curl -s -o /tmp/smoke_ingest.json -w "%{http_code}" -X POST "$BASE_URL/ingest" -F "company=demo")
check "ingest status (no file)" 400 "$INGEST_STATUS"

echo "== /openapi.json =="
DOCS_STATUS=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/openapi.json")
check "openapi status" 200 "$DOCS_STATUS"

exit $FAILED
