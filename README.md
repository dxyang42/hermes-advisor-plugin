# Hermes Advisor Plugin

A plugin for [Hermes Agent](https://hermes-agent.nousresearch.com/) that provides a `consult_advisor` tool and a `/advisor` slash command. Route your toughest questions to a smarter, more expensive LLM for high-level strategic guidance.

---

## Features

- **`consult_advisor` tool** — Call from any agent workflow when stuck or facing high-stakes decisions
- **`/advisor` slash command** — Ask directly in chat: `/advisor How should I architect this microservice?`
- **Multi-backend support** — OpenAI-compatible, Anthropic, OpenRouter, xAI, Nous, Bedrock
- **Streaming support** — Anthropic responses stream in real-time
- **Configurable** — Model, system prompt, temperature, max_tokens all via `config.yaml`

---

## Installation

Copy the `advisor/` directory into your Hermes plugins folder:

```bash
cp -r advisor ~/.hermes/plugins/
```

Then restart Hermes or run `hermes tools` to reload.

---

## Configuration

Add an `advisor:` block to your `~/.hermes/config.yaml`:

```yaml
advisor:
  enabled: true
  provider: anthropic          # anthropic | openai | openrouter | xai | nous | bedrock
  model: claude-opus-4-7       # or gpt-4, deepseek-v4, etc.
  base_url: https://api.anthropic.com
  api_key: ${ADVISOR_API_KEY}  # or hardcode / use env var
  max_tokens: 4096
  temperature: 0.3
  system_prompt: |
    You are a senior technical advisor. Provide concise, high-level strategic guidance.
    Focus on approach, pitfalls, and key insights. Be direct and actionable.
```

### API Key Resolution (fallback chain)

| Provider | Env vars checked (in order) |
|----------|----------------------------|
| Anthropic | `ADVISOR_API_KEY` → `ANTHROPIC_API_KEY` |
| OpenRouter | `OPENROUTER_API_KEY` |
| OpenAI | `OPENAI_API_KEY` |
| Nous | `NOUS_API_KEY` |
| Other | `ADVISOR_API_KEY` → `OPENAI_API_KEY` |

---

## Usage

### As a tool (from agent workflows)

```python
# The agent automatically has access to consult_advisor
consult_advisor(
    question="Should I use Kafka or RabbitMQ for this event pipeline?",
    context="10k events/sec, need exactly-once semantics, team knows Kafka"
)
```

Returns JSON:
```json
{
  "success": true,
  "advice": "...",
  "model": "claude-opus-4-7",
  "api_mode": "anthropic_messages"
}
```

### As a slash command (in chat)

```
/advisor Should I refactor this monolith to microservices now or wait?
```

---

## Project Structure

```
advisor/
├── __init__.py      # Plugin logic — tool registration, API routing, streaming
├── plugin.yaml      # Hermes plugin manifest
└── README.md        # This file
```

---

## License

MIT — do whatever you want, no warranty.

---

*Built for Hermes Agent. Questions? Open an issue.*
