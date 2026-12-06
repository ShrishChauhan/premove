"""Check each size preset against the production Compose file.

Run from the repo root: `python tools/deploy/check_sizes.py`. Standard library only.
For each preset it fails when a service lacks mem_limit or restart, publishes a
host port, or the limits sum over SIZE_BUDGET_MB. Prints one line per preset.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

SIZES_DIR = Path("tools/deploy/sizes")
UNITS = {"": 1, "b": 1, "k": 1024, "m": 1024**2, "g": 1024**3}


def to_bytes(value: object) -> int:
    """Return a Compose memory value ("160m", "167772160" or an int) in bytes."""
    match = re.fullmatch(r"(\d+)([bkmg]?)b?", str(value).strip().lower())
    if not match:
        raise ValueError(f"unreadable memory value: {value}")
    return int(match.group(1)) * UNITS[match.group(2)]


def read_budget(preset: Path) -> int:
    """Return SIZE_BUDGET_MB from a preset file."""
    for line in preset.read_text().splitlines():
        if line.startswith("SIZE_BUDGET_MB="):
            return int(line.split("=", 1)[1])
    raise ValueError(f"{preset} has no SIZE_BUDGET_MB")


def check(preset: Path) -> list[str]:
    """Return the problems of one preset. An empty list means it passes."""
    # .env.example gives placeholders for the required secrets. Only the structure counts here.
    command = [
        *("docker", "compose", "--env-file", ".env.example", "--env-file", str(preset)),
        *("-f", "compose.yaml", "-f", "compose.prod.yaml"),
        *("--profile", "full", "--profile", "tunnel", "config", "--format", "json"),
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        return [f"docker compose config failed: {result.stderr.strip()}"]
    services = json.loads(result.stdout)["services"]
    problems = []
    total = 0
    for name, service in sorted(services.items()):
        if "mem_limit" not in service:
            problems.append(f"{name} has no mem_limit")
        else:
            total += to_bytes(service["mem_limit"])
        if not service.get("restart"):
            problems.append(f"{name} has no restart policy")
        if service.get("ports"):
            problems.append(f"{name} publishes a host port")
    total_mb = total // 1024**2
    budget = read_budget(preset)
    if total_mb > budget:
        problems.append(f"limits sum to {total_mb} MB, over the {budget} MB budget")
    return problems or [f"OK, {len(services)} services, {total_mb} of {budget} MB"]


def main() -> int:
    """Check every preset and print one line each.

    Returns:
        The exit code: 0 when every preset passes, else 1.
    """
    failed = False
    for preset in sorted(SIZES_DIR.glob("*.env")):
        lines = check(preset)
        ok = len(lines) == 1 and lines[0].startswith("OK")
        failed = failed or not ok
        print(f"{preset.stem}: {'; '.join(lines)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
