#!/bin/bash
set -euo pipefail
umask 022
base=/opt/popcorn
command=${SSH_ORIGINAL_COMMAND:-}
if [[ ! "$command" =~ ^deploy\ ([a-f0-9]{40})$ ]]; then
  echo 'Only a production commit deployment is permitted.' >&2
  exit 2
fi
commit=${BASH_REMATCH[1]}
exec 9>"$base/runtime/deploy.lock"
flock -w 300 9
if [[ ! -d "$base/repo/.git" ]]; then
  git clone --no-checkout https://github.com/sleepingcat4/popcorn.git "$base/repo"
fi
git -C "$base/repo" fetch --prune origin main
actual=$(git -C "$base/repo" rev-parse origin/main)
if [[ "$commit" != "$actual" ]]; then echo 'Superseded commit; deploy the current main branch.' >&2; exit 3; fi
release="$base/releases/$commit"
mkdir -p "$release"
git -C "$base/repo" archive "$commit" | tar -x -C "$release"
python3 -m venv "$release/.venv"
"$release/.venv/bin/pip" --cache-dir "$base/cache/pip" -q install -r "$release/requirements.txt"
"$release/.venv/bin/python" -m pytest "$release/tests" -q
previous=$(readlink "$base/runtime/current" || true)
ln -sfn "$release" "$base/runtime/next"
mv -Tf "$base/runtime/next" "$base/runtime/current"
sudo /usr/bin/systemctl restart popcorn.service
healthy=0
for attempt in $(seq 1 30); do
  if curl --fail --silent --max-time 3 http://127.0.0.1:18920/api/health >/dev/null; then healthy=1; break; fi
  sleep 1
done
if [[ "$healthy" != 1 ]]; then
  if [[ -n "$previous" ]]; then
    ln -sfn "$previous" "$base/runtime/next"
    mv -Tf "$base/runtime/next" "$base/runtime/current"
    sudo /usr/bin/systemctl restart popcorn.service
  fi
  echo 'Health check failed; prior release restored when available.' >&2
  exit 4
fi
printf '%s\n' "$commit" > "$base/runtime/deployed-commit"
echo "Deployed $commit"
