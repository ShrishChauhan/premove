#!/usr/bin/env bash
# Deploy the production stack on the VM. Run from the repo root:
#   tools/deploy/deploy.sh [ref] [--no-migrate]
# ref defaults to origin/main. --no-migrate skips Alembic (rollback.sh passes it).
# Steps: check, check out ref, build missing images, check config, migrate, restart, smoke test.
# PREMOVE_NO_FETCH=1 skips git fetch (CI). DEPLOY_SIZE in the environment overrides .env.
set -euo pipefail

# The body sits in main(), because git checkout rewrites this file while bash reads it.
# bash reads the rewritten file after main returns, so exit on the same line.
main() {
  local ref=origin/main migrate=true arg
  for arg in "$@"; do
    case "$arg" in
      --no-migrate) migrate=false ;;
      -*) fail "Unknown option: $arg" ;;
      *) ref=$arg ;;
    esac
  done

  [ -f .env ] || fail "No .env in $(pwd). Copy .env.example to .env and write the real values."
  git diff --quiet HEAD || fail "Tracked files have changes. Commit or discard them first."

  size=${DEPLOY_SIZE:-$(env_value DEPLOY_SIZE)}
  case "$size" in
    1g | 12g | 24g) ;;
    *) fail "DEPLOY_SIZE must be 1g, 12g or 24g, not '$size'." ;;
  esac
  warn_low_memory

  if [ "${PREMOVE_NO_FETCH:-0}" != 1 ]; then
    git fetch --quiet origin
  fi
  git checkout --quiet --detach "$ref"
  local tag
  tag=$(git rev-parse --short HEAD)
  export PREMOVE_TAG=$tag
  echo "Deploying $tag at size $size"

  local tunnel=true
  profiles=(--profile full)
  if [ "$(env_value CLOUDFLARE_TUNNEL_TOKEN)" = changeme ]; then
    echo "Warning: CLOUDFLARE_TUNNEL_TOKEN is changeme, so the tunnel stays off."
    tunnel=false
  else
    profiles+=(--profile tunnel)
  fi

  if ! images_exist "$tag"; then
    fonts_preflight
    compose build api worker web
  fi

  echo "Checking production settings"
  compose run --rm --no-deps api python -m premove.config_check

  compose up -d --wait postgres valkey
  if [ "$migrate" = true ]; then
    compose run --rm api alembic upgrade head
    compose run --rm api alembic current
  fi

  compose up -d --no-deps --wait api worker scheduler web
  if [ "$tunnel" = true ]; then
    compose up -d --no-deps --wait cloudflared
  fi

  smoke_test
  printf '%s %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$tag" "$size" >>.deploy-history
  prune_images
  echo "Deployed $tag at size $size"
}

fail() {
  echo "deploy: $*" >&2
  exit 1
}

# Reads one value from .env without running it as shell code.
env_value() {
  sed -n "s/^$1=//p" .env | tail -n 1
}

compose() {
  docker compose --env-file .env --env-file "tools/deploy/sizes/$size.env" \
    -f compose.yaml -f compose.prod.yaml "${profiles[@]}" "$@"
}

warn_low_memory() {
  local total_mb budget_mb
  total_mb=$(awk '/^MemTotal:/ { print int($2 / 1024) }' /proc/meminfo)
  budget_mb=$(sed -n 's/^SIZE_BUDGET_MB=//p' "tools/deploy/sizes/$size.env")
  if [ "$total_mb" -lt "$budget_mb" ]; then
    echo "Warning: this machine has $total_mb MB. Preset $size needs about $budget_mb MB."
  fi
}

images_exist() {
  local name
  for name in api worker web; do
    docker image inspect "premove-$name:$1" >/dev/null 2>&1 || return 1
  done
}

# next/font downloads the fonts while the web image builds.
# Any HTTP answer proves egress. The bare hosts answer 404, so no -f.
fonts_preflight() {
  local host
  for host in fonts.googleapis.com fonts.gstatic.com; do
    if ! curl -sSI --max-time 10 -o /dev/null "https://$host"; then
      fail "The web build downloads fonts from Google. Allow egress to fonts.googleapis.com and fonts.gstatic.com."
    fi
  done
}

# Runs inside web, because no service publishes a host port.
# /api/docs answers 404 in production, which proves APP_ENV reached the API.
smoke_test() {
  echo "Smoke test"
  # shellcheck disable=SC2016 # The single quotes hold JavaScript, not shell.
  compose exec -T web node -e '
    const checks = [["/", 200], ["/api/healthz", 200], ["/api/docs", 404]];
    (async () => {
      let ok = true;
      for (const [path, want] of checks) {
        const status = (await fetch("http://127.0.0.1:3000" + path)).status;
        console.log(`${path} ${status}`);
        if (status !== want) ok = false;
      }
      process.exit(ok ? 0 : 1);
    })().catch((err) => { console.error(err); process.exit(1); });
  ' || fail "Smoke test failed. Read the logs: docker compose ... logs api web"
}

# Keeps the images of the last 3 deployed commits, so a rollback needs no build.
prune_images() {
  local keep ref
  keep=$(awk '{ print $2 }' .deploy-history | tac | awk '!seen[$0]++' | head -n 3)
  for ref in $(docker image ls --filter 'reference=premove-*' --format '{{.Repository}}:{{.Tag}}'); do
    if ! grep -qxF "${ref##*:}" <<<"$keep"; then
      docker image rm "$ref" >/dev/null || echo "Warning: could not remove $ref"
    fi
  done
}

main "$@"; exit
