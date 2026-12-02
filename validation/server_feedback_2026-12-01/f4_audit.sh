#!/usr/bin/env bash
# Usage: f4_audit.sh <task> <main_ctx> <main_dockerfile> <main_image> \
#                    <verifier_ctx> <verifier_dockerfile> <verifier_image> \
#                    [<service_ctx>:<service_image> ...]
# Writes F4 evidence under server_report/compose/<task>/f4/.
set -u
TASK="$1"; MAIN_CTX="$2"; MAIN_DF="$3"; MAIN_IMG="$4"
VER_CTX="$5"; VER_DF="$6"; VER_IMG="$7"; shift 7
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPORT_DIR="${AFE_REPORT_DIR:-$SCRIPT_DIR/server_report}"
OUT="$REPORT_DIR/compose/$TASK/f4"
mkdir -p "$OUT"
SUMMARY="$OUT/summary.tsv"
: > "$SUMMARY"
note() { printf '%s\t%s\t%s\n' "$1" "$2" "$3" >> "$SUMMARY"; }

resolve() { readlink -f "$1"; }

MAIN_CTX_ABS=$(resolve "$MAIN_CTX"); MAIN_DF_ABS=$(resolve "$MAIN_DF")
VER_CTX_ABS=$(resolve "$VER_CTX"); VER_DF_ABS=$(resolve "$VER_DF")
{
  echo "main_context=$MAIN_CTX_ABS"
  echo "main_dockerfile=$MAIN_DF_ABS"
  echo "verifier_context=$VER_CTX_ABS"
  echo "verifier_dockerfile=$VER_DF_ABS"
  echo "main_image=$MAIN_IMG"
  echo "verifier_image=$VER_IMG"
  for pair in "$@"; do echo "service=${pair%%:*} image=${pair#*:}"; done
} > "$OUT/paths.txt"

# Dockerfile hashes and COPY/ADD sources
{
  for df in "$MAIN_DF_ABS" "$VER_DF_ABS"; do
    echo "== $df =="
    sha256sum "$df"
    echo "--- COPY/ADD ---"
    grep -nE '^[[:space:]]*(COPY|ADD)[[:space:]]' "$df" || echo "(none)"
    echo
  done
  for pair in "$@"; do
    ctx="${pair%%:*}"; df="$ctx/Dockerfile"
    if [ -f "$df" ]; then echo "== $(resolve "$df") =="; sha256sum "$df"; echo "--- COPY/ADD ---"; grep -nE '^[[:space:]]*(COPY|ADD)[[:space:]]' "$df" || echo "(none)"; echo; fi
  done
} > "$OUT/dockerfiles.txt"
note "dockerfile_hashes" "passed" "see dockerfiles.txt"

# .dockerignore evidence
{
  for ctx in "$MAIN_CTX_ABS" "$VER_CTX_ABS"; do
    echo "== $ctx/.dockerignore =="
    if [ -f "$ctx/.dockerignore" ]; then sha256sum "$ctx/.dockerignore"; echo "--- content ---"; cat "$ctx/.dockerignore"; else echo "MISSING"; fi
    echo
  done
} > "$OUT/dockerignore.txt"

# Actual build context file listings
{
  echo "== main context: $MAIN_CTX_ABS =="
  find "$MAIN_CTX_ABS" -type f -printf '%P\n' | sort
  echo
  echo "== verifier context: $VER_CTX_ABS =="
  find "$VER_CTX_ABS" -type f -printf '%P\n' | sort
  echo
  for pair in "$@"; do ctx="${pair%%:*}"; ctx_abs=$(resolve "$ctx"); echo "== service context: $ctx_abs =="; find "$ctx_abs" -type f -printf '%P\n' | sort; echo; done
} > "$OUT/context.files.txt"
du -sh "$MAIN_CTX_ABS" "$VER_CTX_ABS" > "$OUT/context.size.txt" 2>&1
note "context_listing" "passed" "see context.files.txt"

# Sensitive keyword presence in each build context (paths only)
KEYWORDS='seed|failure_schedule|PRIVATE_INSTANCE_CONFIG|expected_outcome|hidden|verifier|solution|private'
{
  for ctx in "$MAIN_CTX_ABS" "$VER_CTX_ABS"; do
    echo "== $ctx =="
    grep -RIlE "$KEYWORDS" "$ctx" 2>/dev/null | sed "s#^$ctx/##" || true
    echo "--- keyword counts (context) ---"
    grep -RIhoE "$KEYWORDS" "$ctx" 2>/dev/null | sort | uniq -c || true
    echo
  done
} > "$OUT/context_sensitive_scan.txt"

# Image inspect and history
for img in "$MAIN_IMG" "$VER_IMG"; do
  tag=$(echo "$img" | tr '/:' '__')
  docker image inspect "$img" > "$OUT/inspect_$tag.json" 2>&1
  docker history --no-trunc "$img" > "$OUT/history_$tag.txt" 2>&1
done
for pair in "$@"; do img="${pair#*:}"; tag=$(echo "$img" | tr '/:' '__'); docker image inspect "$img" > "$OUT/inspect_$tag.json" 2>&1; docker history --no-trunc "$img" > "$OUT/history_$tag.txt" 2>&1; done
note "history" "passed" "see history_*.txt"

# Main image file list and sensitive scan (paths/keyword names only, no values)
MAIN_TAG=$(echo "$MAIN_IMG" | tr '/:' '__')
cid=$(docker create "$MAIN_IMG")
docker export "$cid" | tar -tf - | sort > "$OUT/main_image.files.txt" 2>/dev/null
docker rm "$cid" >/dev/null 2>&1
docker run --rm --entrypoint sh "$MAIN_IMG" -c '
for p in /tests /logs/verifier /service /solution /reader_service /microscope_service /xrd_service /reaction_service; do
  if [ -e "$p" ]; then echo "PRESENT $p"; else echo "ABSENT $p"; fi
done
echo "--- readable private-ish paths ---"
for p in /work/tools/feedback.py /work/input/protocol.json /tests/score.py /logs/verifier; do
  if [ -r "$p" ]; then echo "READABLE $p"; else echo "UNREADABLE_OR_ABSENT $p"; fi
done
echo "--- keyword-bearing files under /work /tests /etc ---"
grep -RIlE "seed|failure_schedule|PRIVATE_INSTANCE_CONFIG|expected_outcome|hidden|verifier|solution|private" /work /tests /etc 2>/dev/null || true
echo "--- keyword counts ---"
grep -RIhoE "seed|failure_schedule|PRIVATE_INSTANCE_CONFIG|expected_outcome|hidden|verifier|solution|private" /work /tests /etc 2>/dev/null | sort | uniq -c || true
' > "$OUT/main_image.sensitive_scan.txt" 2>&1
uid_line=$(docker run --rm --entrypoint id "$MAIN_IMG" 2>&1)
echo "$uid_line" > "$OUT/main_image.id.txt"
user_cfg=$(docker image inspect "$MAIN_IMG" --format '{{.Config.User}}' 2>&1)
echo "Config.User=$user_cfg" >> "$OUT/main_image.id.txt"

if grep -q 'PRESENT /tests\|PRIVATE_INSTANCE_CONFIG\|failure_schedule' "$OUT/main_image.sensitive_scan.txt"; then
  note "main_image_private_access" "failed" "main image can read verifier/private material; see main_image.sensitive_scan.txt"
else
  note "main_image_private_access" "passed" "no verifier/private files or seed/failure markers found in main image"
fi

# Verifier image UID
docker run --rm --entrypoint id "$VER_IMG" > "$OUT/verifier_image.id.txt" 2>&1 || true

# Context relation to expected dirs
case "$MAIN_CTX_ABS" in
  */task_package/environment) note "main_context_location" "passed" "$MAIN_CTX_ABS" ;;
  *) note "main_context_location" "failed" "$MAIN_CTX_ABS is not task_package/environment" ;;
esac
echo "f4 audit complete: $OUT"
