"""A small cached client for an OpenAI-compatible chat endpoint (E7). Standard library only.

Settings come from four variables: `COACH_EVAL_BASE_URL`, `COACH_EVAL_API_KEY`,
`COACH_EVAL_GEN_MODEL` and `COACH_EVAL_JUDGE_MODEL`. The process environment wins. Otherwise
the client reads these four names from the repo `.env` and ignores every other line.

The key never reaches the cache, a log or an error message. Errors name the variable or the
model, never a value.
"""

import hashlib
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from premove_ml.paths import ML_ROOT

ENV_NAMES = (
    "COACH_EVAL_BASE_URL",
    "COACH_EVAL_API_KEY",
    "COACH_EVAL_GEN_MODEL",
    "COACH_EVAL_JUDGE_MODEL",
)
ENV_FILE = ML_ROOT.parent / ".env"
PLACEHOLDER = "changeme"
TEMPERATURE = 0.0
USER_AGENT = "premove-coach-eval/1"
"""Some endpoints reject the default urllib user agent with HTTP 403."""
MODEL_PARAMS: dict[str, dict[str, Any]] = {
    "qwen/": {"reasoning_effort": "none"},
    "openai/gpt-oss": {"reasoning_effort": "low", "include_reasoning": False},
}
"""Extra request fields by model id prefix (Groq). Qwen runs without thinking, as in the
ACT-Eval "No-Think" rows. gpt-oss cannot turn reasoning off, so it reasons briefly.
"""
RETRY_STATUS = frozenset({429, 500, 502, 503, 504})

type Transport = Callable[[str, bytes | None, dict[str, str], float], tuple[int, bytes]]
"""Sends one request: url, JSON body (None for GET), headers, timeout. Returns status and body."""


class ConfigError(Exception):
    """A setting is missing. The message names the variable, never a value."""


class LlmError(Exception):
    """A call failed. The message names the model and the HTTP status, never the key."""


class CallCapError(LlmError):
    """The run reached `--max-calls` live calls. Rerun later: the cache resumes it."""


@dataclass(frozen=True)
class Config:
    """The four settings. `repr` hides the key."""

    base_url: str
    api_key: str = field(repr=False)
    gen_model: str
    judge_model: str


def read_env_file(path: Path, names: tuple[str, ...] = ENV_NAMES) -> dict[str, str]:
    """The named variables from a dotenv file. Every other line is skipped unread."""
    if not path.exists():
        return {}
    out = {}
    for line in path.read_text("utf-8").splitlines():
        name, sep, value = line.partition("=")
        if sep and name.strip() in names:
            out[name.strip()] = value.strip().strip("'\"")
    return out


def load_config(
    environ: Mapping[str, str], env_file: Path | None = ENV_FILE, need_models: bool = True
) -> Config:
    """The four settings. The environment wins over the file.

    Args:
        environ: The process environment.
        env_file: The dotenv file. Only the four names are read.
        need_models: False lets the model names stay placeholders, for listing models.

    Raises:
        ConfigError: A variable is missing or still the placeholder. Names the variable only.
    """
    from_file = read_env_file(env_file) if env_file else {}
    values = {n: environ.get(n) or from_file.get(n, "") for n in ENV_NAMES}
    needed = ENV_NAMES if need_models else ENV_NAMES[:2]
    bad = [n for n in needed if not values[n] or values[n] == PLACEHOLDER]
    if bad:
        raise ConfigError(f"Set {', '.join(bad)} in .env. The coach eval cannot call the LLM.")
    return Config(*(values[n] for n in ENV_NAMES))


def urllib_transport(
    url: str, body: bytes | None, headers: dict[str, str], timeout: float
) -> tuple[int, bytes]:
    """Send one request with urllib. Network errors return status 599."""
    request = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return int(response.status), response.read()
    except urllib.error.HTTPError as err:
        return int(err.code), err.read()
    except (urllib.error.URLError, TimeoutError) as err:
        return 599, str(getattr(err, "reason", err)).encode()


def _safe(text: str, key: str) -> str:
    """The text, unless it holds any 6 characters of the key in a row."""
    if any(key[i : i + 6] in text for i in range(max(len(key) - 5, 0))):
        return "(message withheld: it echoed the key)"
    return text[:200]


def _error_text(body: bytes) -> str:
    try:
        data = json.loads(body)
        err = data[0]["error"] if isinstance(data, list) else data["error"]
        return str(err.get("message", ""))
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        return ""


def model_params(model: str) -> dict[str, Any]:
    """The extra request fields for a model id, or none."""
    for prefix, params in MODEL_PARAMS.items():
        if model.startswith(prefix):
            return dict(params)
    return {}


class LlmClient:
    """Chat calls with a disk cache keyed by sha256 of (model, prompt, temperature)."""

    def __init__(
        self,
        config: Config,
        cache_dir: Path,
        transport: Transport = urllib_transport,
        max_calls: int | None = None,
        min_interval: float = 0.0,
        retries: int = 8,
        sleep: Callable[[float], None] = time.sleep,
        timeout: float = 120.0,
    ) -> None:
        """Set up the client. `max_calls` caps live calls. `min_interval` spaces them in seconds."""
        self.config, self.cache_dir, self.transport = config, cache_dir, transport
        self.max_calls, self.min_interval, self.retries = max_calls, min_interval, retries
        self.sleep, self.timeout = sleep, timeout
        self.live = self.cached = 0
        self.tokens: dict[str, int] = {}
        """Tokens used by live calls, per model, as the endpoint reports them."""
        self._last = 0.0

    def _path(self, model: str, prompt: str) -> Path:
        extra = model_params(model)
        key = json.dumps(
            [model, prompt, TEMPERATURE, *([extra] if extra else [])], ensure_ascii=False
        )
        digest = hashlib.sha256(key.encode()).hexdigest()
        return self.cache_dir / digest[:2] / f"{digest}.json"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        }

    def _send(self, model: str, url: str, body: bytes | None) -> bytes:
        for attempt in range(self.retries + 1):
            wait = self.min_interval - (time.monotonic() - self._last)
            if wait > 0:
                self.sleep(wait)
            self._last = time.monotonic()
            status, raw = self.transport(url, body, self._headers(), self.timeout)
            if status == 200:
                return raw
            if status not in RETRY_STATUS or attempt == self.retries:
                detail = _safe(_error_text(raw), self.config.api_key)
                hint = " The free tier limit may be spent: rerun later." if status == 429 else ""
                raise LlmError(
                    f"LLM call to model {model} failed with HTTP {status}.{hint} {detail}".rstrip()
                )
            self.sleep(min(60.0, 4.0 * 2**attempt))
        raise AssertionError("unreachable")

    def chat(self, model: str, prompt: str) -> str:
        """One chat answer. Cached answers cost no call."""
        path = self._path(model, prompt)
        if path.exists():
            self.cached += 1
            return str(json.loads(path.read_text("utf-8"))["response"])
        if self.max_calls is not None and self.live >= self.max_calls:
            raise CallCapError(f"Reached {self.max_calls} live calls. Rerun to continue.")
        body: dict[str, Any] = {
            "model": model,
            "temperature": TEMPERATURE,
            "messages": [{"role": "user", "content": prompt}],
            **model_params(model),
        }
        raw = self._send(
            model, self.config.base_url.rstrip("/") + "/chat/completions", json.dumps(body).encode()
        )
        self.live += 1
        try:
            data = json.loads(raw)
            text = str(data["choices"][0]["message"]["content"] or "")
        except (ValueError, KeyError, IndexError, TypeError):
            raise LlmError(f"LLM call to model {model} returned no answer.") from None
        used = int((data.get("usage") or {}).get("total_tokens") or 0)
        self.tokens[model] = self.tokens.get(model, 0) + used
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {"model": model, "response": text, "tokens": used}
        path.write_text(json.dumps(record), "utf-8", newline="\n")
        return text

    def models(self) -> list[str]:
        """The model ids the endpoint offers to this key."""
        raw = self._send("(list)", self.config.base_url.rstrip("/") + "/models", None)
        return sorted(str(m["id"]) for m in json.loads(raw).get("data", []))
