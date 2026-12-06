#!/usr/bin/env bash
# Reads changed file paths on stdin, one per line.
# Prints which CI job groups must run: python=, ml=, web=, docker=, chess_py= with true or false.
# A new top-level code folder needs a pattern here, or no code job runs for it.
set -euo pipefail

files=$(cat)

matches() {
  if grep -qE "$1" <<<"$files"; then echo true; else echo false; fi
}

all=$(matches '^\.github/(workflows/ci\.yml|scripts/ci-changes\.sh)$')
# The API replays uploaded games with chess-core-py, so its changes run the API tests.
python=$(matches '^(api/|workers/|packages/chess-core-py/|pyproject\.toml$|uv\.lock$|\.python-version$)')
# premove_ml imports premove_chess, so chess-core-py changes run the ml tests too.
ml=$(matches '^(ml/|packages/chess-core-py/|pyproject\.toml$|uv\.lock$|\.python-version$)')
# The Python chess-core port reads the TypeScript package's fixtures.
chess_py=$(matches '^(packages/chess-core-py/|packages/chess-core/fixtures/|pyproject\.toml$|uv\.lock$|\.python-version$)')
# The web guest planner reads the API's guest session cases.
web=$(matches '^(web/|packages/|package\.json$|package-lock\.json$|\.nvmrc$|api/tests/fixtures/sessions/guest_sessions\.json$)')
# The docker job also deploys the production stack (compose.prod.yaml, tools/deploy/).
compose=$(matches '^(compose\.yaml$|compose\.prod\.yaml$|\.dockerignore$|\.env\.example$|tools/deploy/)')

if [ "$all" = true ]; then
  python=true ml=true web=true compose=true chess_py=true
fi
# The web job checks the API client against the API schema, so API changes run it too.
if [ "$python" = true ]; then
  web=true
fi
docker=$compose
# Both images copy ml/ and chess-core-py/ pyproject.toml for the uv lock check.
if grep -qE '^(ml|packages/chess-core-py)/pyproject\.toml$' <<<"$files"; then
  docker=true
fi
if [ "$web" = true ]; then
  docker=true
fi

echo "python=$python"
echo "ml=$ml"
echo "web=$web"
echo "docker=$docker"
echo "chess_py=$chess_py"
