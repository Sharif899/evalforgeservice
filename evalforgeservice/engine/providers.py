"""Model providers: clients for the models under test, and the judge.

The model under test is always BYOK. The submitter supplies their own
key with the run, the worker holds it in memory for that run only,
and it is wiped from the database when the run finishes. The service
never reads a model key from its own environment for a submitted run.

The judge is the opposite: it runs on Sherif's own keys, behind a
daily cap, and it is the only model call the service pays for out of
his free quota. Judge keys come from the environment only. A key is never logged, printed, or stored.
"""

from __future__ import annotations

import ipaddress
import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
OPENAI_ENDPOINT = "https://api.openai.com/v1/chat/completions"

PROVIDERS = ("gemini", "groq", "openai", "custom")

PROVIDER_MODELS = {
    "gemini": ["gemini-3.5-flash-lite"],
    "groq": ["openai/gpt-oss-120b", "openai/gpt-oss-20b"],
    "openai": [],
    "custom": [],
}

PROVIDER_ENDPOINTS = {
    "gemini": GEMINI_ENDPOINT,
    "groq": GROQ_ENDPOINT,
    "openai": OPENAI_ENDPOINT,
}


class ModelError(RuntimeError):
    """A model call failed. The message never contains a key."""


@dataclass
class ModelResponse:
    text: str
    latency_ms: float
    prompt_chars: int
    response_chars: int

    @property
    def est_prompt_tokens(self) -> int:
        return max(1, self.prompt_chars // 4)

    @property
    def est_response_tokens(self) -> int:
        return max(1, self.response_chars // 4)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ModelError("redirect refused, verify the endpoint")


class ChatClient:
    """One OpenAI compatible chat completions client, built from an
    explicit key. The key lives in this object only, never on disk."""

    def __init__(self, endpoint: str, api_key: str, model: str,
                 user_agent: str = "evalforgeservice/0.1"):
        if not api_key:
            raise ModelError("missing API key for this provider")
        self.endpoint = endpoint
        self.model = model
        self.user_agent = user_agent
        self._api_key = api_key

    def complete(self, prompt: str, system: str | None = None,
                 max_tokens: int = 400, timeout: int = 60) -> ModelResponse:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": max_tokens,
        }
        request = urllib.request.Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
                "User-Agent": self.user_agent,
            },
            method="POST",
        )
        opener = urllib.request.build_opener(_NoRedirect())
        started = time.monotonic()
        try:
            with opener.open(request, timeout=timeout) as response:
                raw = response.read(1_000_001)
                if len(raw) > 1_000_000:
                    raise ModelError("provider response too large")
                body = json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read(4096).decode("utf-8", errors="replace")[:300]
            # A provider error body must never carry the key back
            # into a persisted run error.
            if self._api_key:
                detail = detail.replace(self._api_key, "[redacted]")
            raise ModelError(f"provider returned {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise ModelError(f"provider request failed: {exc.reason}") from exc
        latency_ms = (time.monotonic() - started) * 1000.0
        text = body["choices"][0]["message"]["content"] or ""
        return ModelResponse(
            text=text,
            latency_ms=latency_ms,
            prompt_chars=len(prompt) + len(system or ""),
            response_chars=len(text),
        )


def _validate_custom_base_url(base_url: str) -> str:
    """Reject a custom base URL the service must never call.

    The submitter key travels as a Bearer header to this URL, and the
    service itself makes the request, so the URL is an SSRF surface:
    https only, no embedded credentials, no localhost or private,
    loopback, link local, reserved or multicast addresses, whether
    written as an IP literal or resolved from a hostname. A hostname
    DNS failure fails closed. DNS rebinding between this check and
    the call remains a known residual risk of any custom endpoint.
    """
    parsed = urllib.parse.urlparse(base_url.strip())
    if parsed.scheme != "https" or not parsed.hostname:
        raise ModelError("custom base_url must be an https URL")
    if parsed.username or parsed.password:
        raise ModelError("custom base_url must not embed credentials")
    if parsed.query or parsed.fragment:
        raise ModelError("custom base_url must not contain query or fragment")
    if parsed.port not in (None, 443):
        raise ModelError("custom base_url must use port 443")
    host = parsed.hostname.rstrip(".").lower()
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise ModelError("custom base_url must be a public host")
    try:
        addresses = [ipaddress.ip_address(host)]
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
            addresses = [ipaddress.ip_address(info[4][0]) for info in infos]
        except (OSError, ValueError) as exc:
            raise ModelError("custom base_url host does not resolve") from exc
    if not addresses:
        raise ModelError("custom base_url host does not resolve")
    for address in addresses:
        mapped = getattr(address, "ipv4_mapped", None)
        if mapped is not None:
            address = mapped
        if not address.is_global:
            raise ModelError("custom base_url must resolve to a public address")
    return base_url.strip().rstrip("/")


def endpoint_for(provider: str, base_url: str | None = None) -> str:
    """The chat completions URL for a provider. A custom provider
    must name its own OpenAI compatible base URL. Known providers
    always use their fixed endpoint: a base_url override would send
    the submitter key to an arbitrary host, so it is refused."""
    if provider == "custom":
        if not base_url:
            raise ModelError("a custom provider needs a base_url")
        return _validate_custom_base_url(base_url) + "/chat/completions"
    if base_url:
        raise ModelError(
            "base_url is only accepted for the custom provider"
        )
    try:
        return PROVIDER_ENDPOINTS[provider]
    except KeyError as exc:
        raise ModelError(f"unknown provider: {provider}") from exc


def validate_model(provider: str, model: str) -> None:
    """Reject an unknown provider or a model that provider does not
    serve. OpenAI and custom providers accept any model name, because
    the caller names the deployment they own."""
    if provider not in PROVIDERS:
        raise ModelError(f"unknown provider: {provider}")
    if not model or not model.strip():
        raise ModelError("model name must not be empty")
    known = PROVIDER_MODELS.get(provider, [])
    if known and model not in known:
        raise ModelError(
            f"unknown model {model!r} for provider {provider}; "
            f"known models: {', '.join(known)}"
        )


def get_client(provider: str, model: str, api_key: str,
               base_url: str | None = None) -> ChatClient:
    """Build the runner for a submitted model, from the submitter's
    own key. Raises ModelError on an unknown provider or model."""
    validate_model(provider, model)
    return ChatClient(endpoint_for(provider, base_url), api_key, model)


def to_model_call(client: ChatClient):
    """Adapt a client to the runner's ModelCall shape:
    call(prompt, system, max_tokens) -> (text, latency, chars, chars)."""
    def call(prompt: str, system: str | None,
             max_tokens: int) -> tuple[str, float, int, int]:
        resp = client.complete(prompt, system=system, max_tokens=max_tokens)
        return (
            resp.text, resp.latency_ms,
            resp.prompt_chars, resp.response_chars,
        )
    return call


def validate_key(provider: str, api_key: str,
                 base_url: str | None = None,
                 timeout: int = 10) -> bool | None:
    """Check a submitter's key with a cheap models list call, before
    a run burns 180 tasks on a rejected key. True when the provider
    accepts the key, False when it answers 401 or 403, None when the
    check itself could not run, in which case the caller proceeds
    and lets the run speak for itself."""
    endpoint = endpoint_for(provider, base_url)
    models_url = endpoint.rsplit("/chat/completions", 1)[0] + "/models"
    request = urllib.request.Request(
        models_url,
        headers={"Authorization": f"Bearer {api_key}"},
        method="GET",
    )
    opener = urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            return response.status == 200
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return False
        return None
    except Exception:  # noqa: BLE001 - a failed check must not block a run
        return None


def supported_models() -> list[dict]:
    """The models the service accepts, for the public /models page."""
    out: list[dict] = []
    for provider in ("gemini", "groq"):
        for model in PROVIDER_MODELS[provider]:
            out.append({
                "provider": provider,
                "model": model,
                "endpoint": PROVIDER_ENDPOINTS[provider],
            })
    out.append({
        "provider": "openai",
        "model": "any OpenAI model name, key required",
        "endpoint": OPENAI_ENDPOINT,
    })
    out.append({
        "provider": "custom",
        "model": "any model name, base_url required",
        "endpoint": "your OpenAI compatible base URL",
    })
    return out


def judge_api_key(provider: str, settings) -> str:
    """The judge key from the environment only."""
    key = ""
    if provider == "gemini":
        key = settings.gemini_api_key
    elif provider == "groq":
        key = settings.groq_api_key
    if key:
        return key
    raise ModelError(f"no judge key available for provider {provider}")


def get_judge_client(model: str, settings) -> ChatClient:
    """Build the judge client for a model name. Gemini is the primary
    judge, Groq is the fallback; the caller decides which to use."""
    if model in PROVIDER_MODELS["gemini"]:
        provider = "gemini"
    elif model in PROVIDER_MODELS["groq"]:
        provider = "groq"
    else:
        raise ModelError(f"unknown judge model: {model}")
    return ChatClient(
        PROVIDER_ENDPOINTS[provider], judge_api_key(provider, settings),
        model, "evalforgeservice-judge/0.1",
    )
