"""Advisor plugin for Hermes Agent.

Provides a `consult_advisor` tool and a `/advisor` slash command that route
questions to a smarter, more expensive model configured under `advisor:` in
config.yaml.

Supports both OpenAI-compatible (`chat_completions`) and Anthropic
(`anthropic_messages`) API modes.
"""

import json
import os
import logging

logger = logging.getLogger(__name__)


def _load_advisor_config() -> dict:
    try:
        from hermes_cli.config import load_config
        cfg = load_config()
        return cfg.get("advisor", {})
    except Exception as exc:
        logger.debug("Could not load advisor config: %s", exc)
        return {}


def _resolve_client_and_model(config: dict):
    """Return (client, model, api_mode) appropriate for the configured backend."""
    base_url = (config.get("base_url") or "").strip()
    api_key = (config.get("api_key") or "").strip()
    provider = (config.get("provider") or "").strip().lower()
    model = (config.get("model") or "claude-opus-4-7").strip()

    # Determine api_mode the same way Hermes core does
    api_mode = "chat_completions"
    if provider == "anthropic" or (not provider and "api.anthropic.com" in base_url.lower()):
        api_mode = "anthropic_messages"
    elif base_url.lower().rstrip("/").endswith("/anthropic"):
        api_mode = "anthropic_messages"
    elif provider in ("openai-codex", "xai"):
        api_mode = "codex_responses"
    elif provider == "bedrock" or "bedrock-runtime" in base_url.lower():
        api_mode = "bedrock_converse"

    if not base_url:
        if provider == "anthropic":
            base_url = "https://api.anthropic.com"
        elif provider == "openai":
            base_url = "https://api.openai.com/v1"
        elif provider == "nous":
            base_url = "https://inference-api.nousresearch.com/v1"
        else:
            base_url = "https://openrouter.ai/api/v1"

    if not api_key:
        if "anthropic.com" in base_url or api_mode == "anthropic_messages":
            api_key = os.getenv("ADVISOR_API_KEY", "") or os.getenv("ANTHROPIC_API_KEY", "")
        elif "openrouter.ai" in base_url:
            api_key = os.getenv("OPENROUTER_API_KEY", "")
        elif "openai.com" in base_url:
            api_key = os.getenv("OPENAI_API_KEY", "")
        elif "nousresearch.com" in base_url:
            api_key = os.getenv("NOUS_API_KEY", "")
        else:
            api_key = os.getenv("ADVISOR_API_KEY", os.getenv("OPENAI_API_KEY", ""))

    if api_mode == "anthropic_messages":
        try:
            import anthropic as _anthropic_sdk
            if _anthropic_sdk is None:
                raise ImportError("anthropic SDK not installed")
            client = _anthropic_sdk.Anthropic(api_key=api_key, base_url=base_url)
        except Exception as exc:
            logger.exception("Failed to create Anthropic client for advisor")
            raise RuntimeError(f"Advisor Anthropic client init failed: {exc}")
    else:
        try:
            from openai import OpenAI
            client = OpenAI(base_url=base_url, api_key=api_key)
        except Exception as exc:
            logger.exception("Failed to create OpenAI client for advisor")
            raise RuntimeError(f"Advisor OpenAI client init failed: {exc}")

    return client, model, api_mode


def _consult(question: str, context: str = "") -> str:
    config = _load_advisor_config()
    if not config.get("enabled", True):
        return json.dumps({"success": False, "error": "Advisor is disabled in config."})

    try:
        client, model, api_mode = _resolve_client_and_model(config)
    except RuntimeError as exc:
        return json.dumps({"success": False, "error": str(exc)})

    system_prompt = config.get(
        "system_prompt",
        (
            "You are a senior technical advisor. Provide concise, high-level strategic guidance. "
            "Focus on approach, pitfalls, and key insights. Be direct and actionable."
        ),
    )

    max_tokens = int(config.get("max_tokens", 4096))
    temperature = float(config.get("temperature", 0.3))

    user_content = f"Question: {question}"
    if context:
        user_content += f"\n\nContext: {context}"

    try:
        if api_mode == "anthropic_messages":
            kwargs = {
                "model": model,
                "max_tokens": max_tokens,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_content}],
                "stream": True,
            }
            if temperature is not None:
                kwargs["temperature"] = temperature
            stream = client.messages.create(**kwargs)
            advice = ""
            for event in stream:
                if getattr(event, "type", None) == "content_block_delta":
                    delta = getattr(event.delta, "text", "")
                    if delta:
                        advice += delta
        else:
            messages = [{"role": "system", "content": system_prompt}]
            messages.append({"role": "user", "content": user_content})
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature,
            )
            advice = response.choices[0].message.content

        return json.dumps({
            "success": True,
            "advice": advice,
            "model": model,
            "api_mode": api_mode,
        })
    except Exception as exc:
        logger.exception("Advisor LLM call failed")
        return json.dumps({"success": False, "error": str(exc)})


def _consult_tool_handler(args: dict, **kwargs) -> str:
    return _consult(
        question=args.get("question", ""),
        context=args.get("context", ""),
    )


def _slash_handler(raw_args: str) -> str:
    text = raw_args.strip()
    if not text:
        return "Usage: /advisor <question> - ask the advisor model for guidance."
    result = json.loads(_consult(text, ""))
    if result.get("success"):
        return f"Advisor ({result.get('model', '?')}) says:\n\n{result['advice']}"
    return f"Advisor error: {result.get('error', 'unknown')}"


def register(ctx):
    ctx.register_tool(
        name="consult_advisor",
        toolset="advisor",
        schema={
            "name": "consult_advisor",
            "description": (
                "Consult a smarter, more expensive advisor model when you are stuck, uncertain, "
                "or facing a high-stakes decision. The advisor does not execute tools; it only "
                "provides analysis, strategy, and recommendations."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {
                        "type": "string",
                        "description": "The specific question you need advice on.",
                    },
                    "context": {
                        "type": "string",
                        "description": (
                            "Relevant background: what you've tried, error messages, constraints, "
                            "current approach."
                        ),
                    },
                },
                "required": ["question"],
            },
        },
        handler=_consult_tool_handler,
        check_fn=lambda: True,
        description="Ask the advisor model for high-level guidance.",
        emoji="?\udfa9",
    )
    ctx.register_command(
        name="advisor",
        handler=_slash_handler,
        description="Ask the advisor model directly: /advisor <question>",
    )
