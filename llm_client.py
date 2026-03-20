"""
DeFi Aegis v2 — LLM Client
Unified interface: Venice AI (primary) -> Groq (fallback)

Venice provides private inference — the agent reasons over sensitive
DeFi risk data without exposing it to centralized providers.
This aligns with the Venice hackathon track: private agents, trusted actions.
"""

import json
import requests
from config import (
    VENICE_API_KEY, VENICE_API_BASE, VENICE_MODEL,
    GROQ_API_KEY, GROQ_MODEL, LLM_PROVIDER,
)

# Try importing groq SDK
try:
    from groq import Groq
    HAS_GROQ = True
except ImportError:
    HAS_GROQ = False


def call_venice(system_prompt: str, user_prompt: str,
                temperature: float = 0.3, max_tokens: int = 2000,
                json_mode: bool = True) -> dict:
    """Call Venice AI API (OpenAI-compatible) with retry on timeout."""
    import time as _time

    headers = {
        "Authorization": f"Bearer {VENICE_API_KEY}",
        "Content-Type": "application/json",
    }
    body = {
        "model": VENICE_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "venice_parameters": {
            "include_venice_system_prompt": False,
        },
    }
    # Venice does not support response_format for most models,
    # so we ask for JSON in the prompt and parse it from the response.
    if json_mode:
        body["messages"][0]["content"] += "\nIMPORTANT: You MUST respond with valid JSON only. No markdown, no code fences, no explanation — just the raw JSON object."

    # Retry up to 2 times on timeout
    last_err = None
    for attempt in range(3):
        try:
            resp = requests.post(
                f"{VENICE_API_BASE}/chat/completions",
                headers=headers,
                json=body,
                timeout=180,
            )
            resp.raise_for_status()
            data = resp.json()

            raw = data["choices"][0]["message"]["content"]
            if json_mode:
                text = raw.strip()
                if text.startswith("```"):
                    text = text.split("\n", 1)[1] if "\n" in text else text[3:]
                    text = text.rsplit("```", 1)[0]
                text = text.strip()
                # Handle partial JSON or thinking preamble
                if not text.startswith("{"):
                    brace = text.find("{")
                    if brace >= 0:
                        text = text[brace:]
                return json.loads(text)
            return {"text": raw}
        except requests.exceptions.Timeout:
            last_err = f"Timeout (attempt {attempt + 1}/3)"
            print(f"    [LLM] Venice timeout, retrying ({attempt + 1}/3)...")
            _time.sleep(2)
            continue
        except json.JSONDecodeError as e:
            # If we got a response but couldn't parse JSON, don't retry
            raise RuntimeError(f"Venice returned invalid JSON: {e}. Raw: {raw[:200]}")
        except Exception:
            raise

    raise requests.exceptions.Timeout(last_err)


def call_groq(system_prompt: str, user_prompt: str,
              temperature: float = 0.3, max_tokens: int = 2000,
              json_mode: bool = True) -> dict:
    """Call Groq API via SDK."""
    if not HAS_GROQ:
        raise RuntimeError("groq package not installed")

    client = Groq(api_key=GROQ_API_KEY)
    kwargs = {
        "model": GROQ_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    response = client.chat.completions.create(**kwargs)
    content = response.choices[0].message.content
    if json_mode:
        return json.loads(content)
    return {"text": content}


def call_llm(system_prompt: str, user_prompt: str,
             temperature: float = 0.3, max_tokens: int = 2000,
             json_mode: bool = True) -> dict:
    """
    Call LLM with automatic fallback.
    Primary: Venice AI (private inference)
    Fallback: Groq
    """
    providers = []
    if LLM_PROVIDER == "venice":
        providers = [("Venice", call_venice), ("Groq", call_groq)]
    else:
        providers = [("Groq", call_groq), ("Venice", call_venice)]

    last_error = None
    for name, fn in providers:
        try:
            print(f"    [LLM] Calling {name} ({VENICE_MODEL if name == 'Venice' else GROQ_MODEL})...")
            result = fn(system_prompt, user_prompt, temperature, max_tokens, json_mode)
            print(f"    [LLM] {name} ✓")
            return result
        except Exception as e:
            print(f"    [LLM] {name} failed: {e}")
            last_error = e
            continue

    raise RuntimeError(f"All LLM providers failed. Last error: {last_error}")
