from __future__ import annotations

import json
import os
from typing import Dict, Generator, Iterable, List, Optional

import requests

OPENAI_CHAT_URL = "https://api.openai.com/v1/chat/completions"
XAI_CHAT_URL = "https://api.x.ai/v1/chat/completions"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

SUPPORTED_PROVIDERS = {"openai", "gemini", "grok", "xai", "x-ai"}

PROVIDER_ALIASES = {
    "x-ai": "xai",
    "grok": "xai",
}

def normalize_provider(provider: str) -> str:
    p = provider.strip().lower()
    return PROVIDER_ALIASES.get(p, p)

def validate_provider_payload(payload: Dict) -> Optional[str]:
    required = ["provider", "api_key", "model", "messages"]
    for key in required:
        if key not in payload:
            return f"Missing required field: {key}"
    provider = normalize_provider(str(payload.get("provider", "")))
    if provider not in SUPPORTED_PROVIDERS:
        return "Unsupported provider. Choose openai, gemini, or grok/xai."
    if not str(payload.get("api_key", "")).strip():
        return "API key is required."
    if not str(payload.get("model", "")).strip():
        return "Model is required."
    if not isinstance(payload.get("messages"), list):
        return "messages must be a list."
    return None

def _clean_messages(messages: List[Dict]) -> List[Dict]:
    cleaned = []
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role", "")).strip().lower()
        content = msg.get("content", "")
        if role not in {"system", "user", "assistant"}:
            continue
        if content is None:
            content = ""
        content = str(content)
        if not content.strip():
            continue
        cleaned.append({"role": role, "content": content})
    return cleaned

def _split_system_prompt(messages: List[Dict], system_prompt: str) -> tuple[str, List[Dict]]:
    cleaned = _clean_messages(messages)
    merged_system = system_prompt.strip()
    filtered = []
    for msg in cleaned:
        if msg["role"] == "system":
            merged_system = f"{merged_system}\n\n{msg['content']}".strip() if merged_system else msg["content"].strip()
        else:
            filtered.append(msg)
    return merged_system, filtered

def _openai_style_headers(api_key: str) -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

def _messages_to_openai(messages: List[Dict], system_prompt: str, max_tokens: int, temperature: float, stream: bool) -> Dict:
    compiled = []
    if system_prompt:
        compiled.append({"role": "system", "content": system_prompt})
    compiled.extend(_clean_messages(messages))
    return {
        "model": None,  # filled by caller
        "messages": compiled,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": stream,
        "stream_options": {"include_usage": True},
    }

def _messages_to_gemini(messages: List[Dict], system_prompt: str, max_tokens: int, temperature: float) -> Dict:
    gemini_contents = []
    for msg in _clean_messages(messages):
        role = "model" if msg["role"] == "assistant" else "user"
        gemini_contents.append(
            {
                "role": role,
                "parts": [{"text": msg["content"]}],
            }
        )
    body = {
        "contents": gemini_contents,
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
        },
    }
    if system_prompt:
        body["systemInstruction"] = {"parts": [{"text": system_prompt}]}
    return body

def _extract_openai_delta(item: Dict) -> str:
    choices = item.get("choices") or []
    if not choices:
        return ""
    delta = choices[0].get("delta") or {}
    return delta.get("content") or ""

def _extract_openai_usage(item: Dict) -> Dict:
    usage = item.get("usage")
    if isinstance(usage, dict):
        return usage
    return {}

def _extract_gemini_text(item: Dict) -> str:
    candidates = item.get("candidates") or []
    if not candidates:
        return ""
    content = candidates[0].get("content") or {}
    parts = content.get("parts") or []
    texts = []
    for part in parts:
        if isinstance(part, dict) and part.get("text"):
            texts.append(part["text"])
    return "".join(texts)

def _extract_gemini_usage(item: Dict) -> Dict:
    usage = item.get("usageMetadata")
    if isinstance(usage, dict):
        return usage
    return {}

def _stream_openai_or_xai(
    *,
    provider: str,
    api_key: str,
    model: str,
    messages: List[Dict],
    system_prompt: str,
    temperature: float,
    max_tokens: int,
    request_timeout: int,
) -> Iterable[Dict]:
    url = OPENAI_CHAT_URL if provider == "openai" else XAI_CHAT_URL
    body = _messages_to_openai(messages, system_prompt, max_tokens, temperature, stream=True)
    body["model"] = model

    with requests.post(
        url,
        headers=_openai_style_headers(api_key),
        json=body,
        stream=True,
        timeout=request_timeout,
    ) as response:
        if response.status_code >= 400:
            try:
                err = response.json()
            except Exception:  # noqa: BLE001
                err = {"error": {"message": response.text}}
            raise RuntimeError(_format_openai_error(err, provider))

        accumulated = ""
        usage = {}
        for raw_line in response.iter_lines(decode_unicode=True):
            if not raw_line:
                continue
            line = raw_line.strip()
            if line == "data: [DONE]":
                break
            if line.startswith("data:"):
                line = line[5:].strip()
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            delta = _extract_openai_delta(item)
            if delta:
                accumulated += delta
                yield {"type": "token", "delta": delta}
            usage = _extract_openai_usage(item) or usage

        yield {"type": "meta", "usage": usage, "full_text": accumulated}

def _format_openai_error(err: Dict, provider: str) -> str:
    msg = ""
    if isinstance(err, dict):
        if "error" in err and isinstance(err["error"], dict):
            msg = err["error"].get("message") or err["error"].get("type") or ""
        else:
            msg = err.get("message") or ""
    provider_name = "OpenAI" if provider == "openai" else "xAI/Grok"
    if "401" in msg or "invalid" in msg.lower() or "api key" in msg.lower():
        return f"{provider_name} rejected the API key: {msg}".strip()
    return f"{provider_name} request failed: {msg or 'Unknown error'}".strip()

def _generate_openai_or_xai(
    *,
    provider: str,
    api_key: str,
    model: str,
    messages: List[Dict],
    system_prompt: str,
    temperature: float,
    max_tokens: int,
    request_timeout: int,
) -> Iterable[Dict]:
    url = OPENAI_CHAT_URL if provider == "openai" else XAI_CHAT_URL
    body = _messages_to_openai(messages, system_prompt, max_tokens, temperature, stream=False)
    body["model"] = model
    body.pop("stream_options", None)

    response = requests.post(
        url,
        headers=_openai_style_headers(api_key),
        json=body,
        timeout=request_timeout,
    )
    if response.status_code >= 400:
        try:
            err = response.json()
        except Exception:  # noqa: BLE001
            err = {"error": {"message": response.text}}
        raise RuntimeError(_format_openai_error(err, provider))
    data = response.json()
    text = ""
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    choices = data.get("choices") or []
    if choices:
        message = choices[0].get("message") or {}
        text = message.get("content") or ""
    if text:
        yield {"type": "token", "delta": text}
    yield {"type": "meta", "usage": usage, "full_text": text}

def _stream_gemini(
    *,
    api_key: str,
    model: str,
    messages: List[Dict],
    system_prompt: str,
    temperature: float,
    max_tokens: int,
    request_timeout: int,
) -> Iterable[Dict]:
    body = _messages_to_gemini(messages, system_prompt, max_tokens, temperature)
    url = f"{GEMINI_BASE_URL}/{model}:streamGenerateContent?alt=sse&key={api_key}"

    with requests.post(url, json=body, stream=True, timeout=request_timeout) as response:
        if response.status_code >= 400:
            try:
                err = response.json()
            except Exception:  # noqa: BLE001
                err = {"error": {"message": response.text}}
            raise RuntimeError(_format_gemini_error(err))

        seen = ""
        usage = {}
        buffer = ""
        for raw in response.iter_content(chunk_size=1024, decode_unicode=True):
            if not raw:
                continue
            buffer += raw
            while "\n" in buffer:
                line, buffer = buffer.split("\n", 1)
                line = line.strip()
                if not line:
                    continue
                if line.startswith("data:"):
                    line = line[5:].strip()
                if line in ("[DONE]", "DONE"):
                    continue
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    continue
                usage = _extract_gemini_usage(item) or usage
                current = _extract_gemini_text(item)
                if not current:
                    continue
                if current.startswith(seen):
                    delta = current[len(seen):]
                elif seen and seen in current:
                    idx = current.find(seen) + len(seen)
                    delta = current[idx:]
                else:
                    delta = current
                if delta:
                    seen += delta
                    yield {"type": "token", "delta": delta}
        yield {"type": "meta", "usage": usage, "full_text": seen}

def _generate_gemini(
    *,
    api_key: str,
    model: str,
    messages: List[Dict],
    system_prompt: str,
    temperature: float,
    max_tokens: int,
    request_timeout: int,
) -> Iterable[Dict]:
    body = _messages_to_gemini(messages, system_prompt, max_tokens, temperature)
    url = f"{GEMINI_BASE_URL}/{model}:generateContent?key={api_key}"
    response = requests.post(url, json=body, timeout=request_timeout)
    if response.status_code >= 400:
        try:
            err = response.json()
        except Exception:  # noqa: BLE001
            err = {"error": {"message": response.text}}
        raise RuntimeError(_format_gemini_error(err))
    data = response.json()
    text = _extract_gemini_text(data)
    usage = _extract_gemini_usage(data)
    if text:
        yield {"type": "token", "delta": text}
    yield {"type": "meta", "usage": usage, "full_text": text}

def _format_gemini_error(err: Dict) -> str:
    if isinstance(err, dict):
        error = err.get("error")
        if isinstance(error, dict):
            message = error.get("message") or error.get("status") or ""
            if "API key" in message or "INVALID_ARGUMENT" in message or "PERMISSION_DENIED" in message:
                return f"Gemini rejected the API key or model: {message}"
            return f"Gemini request failed: {message}"
    return "Gemini request failed with an unknown error."

def stream_provider_response(
    *,
    provider: str,
    api_key: str,
    model: str,
    messages: List[Dict],
    system_prompt: str,
    temperature: float,
    max_tokens: int,
    stream: bool,
    request_timeout: int,
) -> Iterable[Dict]:
    provider = normalize_provider(provider)
    system_prompt, filtered_messages = _split_system_prompt(messages, system_prompt)

    if provider == "gemini":
        return _stream_gemini(
            api_key=api_key,
            model=model,
            messages=filtered_messages,
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            request_timeout=request_timeout,
        ) if stream else _generate_gemini(
            api_key=api_key,
            model=model,
            messages=filtered_messages,
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            request_timeout=request_timeout,
        )

    if provider in {"openai", "xai"}:
        return _stream_openai_or_xai(
            provider=provider,
            api_key=api_key,
            model=model,
            messages=filtered_messages,
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            request_timeout=request_timeout,
        ) if stream else _generate_openai_or_xai(
            provider=provider,
            api_key=api_key,
            model=model,
            messages=filtered_messages,
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            request_timeout=request_timeout,
        )

    raise RuntimeError(f"Unsupported provider: {provider}")
