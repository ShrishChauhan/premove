#!/usr/bin/env bash
# Roll back to an earlier deploy. Run from the repo root:
#   tools/deploy/rollback.sh [sha]
# sha defaults to the newest .deploy-history entry with a different commit from the last one.
# It reuses that commit's images and skips migrations: old code cannot run
# alembic upgrade head against a newer revision. Migrations stay backward compatible
# for one release (Phase F decision), so the old code runs on the newer schema.
set -euo pipefail

# The body sits in main(), because deploy.sh checks out an older commit that rewrites this file.
# bash reads the rewritten file after main returns, so exit on the same line.
main() {
  [ -f .deploy-history ] || fail "No .deploy-history. Nothing to roll back to."
  local current sha
  current=$(tail -n 1 .deploy-history | awk '{ print $2 }')
  if [ $# -ge 1 ]; then
    sha=$1
  else
    sha=$(awk '{ print $2 }' .deploy-history | tac | grep -vxF "$current" | head -n 1 || true)
    [ -n "$sha" ] || fail "Every deploy in .deploy-history is $current. Pass a sha."
  fi
  echo "Rolling back from $current to $sha"
  tools/deploy/deploy.sh "$sha" --no-migrate
}

fail() {
  echo "rollback: $*" >&2
  exit 1
}

main "$@"; exit
