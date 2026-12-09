# hermes-gemini-proxy

A [Hermes Agent](https://hermes-agent.nousresearch.com) model-provider plugin that talks to Gemini's
**native** `generateContent` API through any proxy or gateway that mirrors the Gemini REST surface.

## The problem

Hermes routes only `generativelanguage.googleapis.com` and Vertex hosts to its native Gemini client.
Point it at a proxy root such as `http://localhost:4000/gemini` and it falls back to the OpenAI client,
calls `/chat/completions`, and gets a 404. You can use the proxy's OpenAI-compatible endpoint instead,
but then you lose native thinking config, thought signatures, and the plugin's token handling.

This plugin owns its transport, so no core patch is needed and `hermes update` leaves it alone.

## Works with

Anything that serves `{base}/v1beta/models/{model}:generateContent`:

- LiteLLM proxy `/gemini` pass-through
- Cloudflare AI Gateway, Portkey, Kong, Envoy or nginx routes to Google
- Your own reverse proxy or corporate LLM gateway

## Requirements

- Hermes Agent with the bundled `google` model-provider plugin enabled (provides `GeminiClient`)
- A proxy exposing the native Gemini API

## Install

```bash
git clone https://github.com/thewulf7/hermes-gemini-proxy.git \
  ~/.hermes/plugins/model-providers/gemini-proxy
```

Discovery picks it up on the next Hermes start. No `config.yaml` entry needed.

## Configure

Add to `~/.hermes/.env`:

```bash
GEMINI_PROXY_BASE_URL=http://localhost:4000/gemini   # proxy root, with or without /v1beta
GEMINI_PROXY_API_KEY=your-proxy-key                  # sent as x-goog-api-key
```

## Use

```bash
hermes chat -q "hi" --provider gemini-proxy -m gemini-2.5-flash
```

Or choose **Gemini via proxy (native)** in `hermes model`. Aliases: `gemini-gateway`, `gemini-native-proxy`.
Model lists come live from `{base}/v1beta/models` (embedding models filtered out), with a small static
fallback if discovery fails.

## How it works

- `create_client` returns the google plugin's `GeminiClient`, forced to `generateContent`. The
  Interactions API exists only on the AI Studio host, so it is never used here.
- `build_extra_body` and `implicit_max_output_tokens` delegate to the stock `gemini` profile, so
  thinking config and token budgets match the first-party provider.
- The google plugin's modules are resolved through the loaded `gemini` profile, because user plugins
  get hashed module names and cannot be imported by a fixed path.

## Disclosure

- **Network:** sends model-list (`GET {base}/v1beta/models`) and inference
  (`POST {base}/v1beta/models/{model}:generateContent` / `:streamGenerateContent`) requests, with the
  prompt, tool schemas and conversation, to the proxy URL you configure in `GEMINI_PROXY_BASE_URL`.
  Nothing goes anywhere else, and there is no telemetry.
- **Credentials:** the key in `GEMINI_PROXY_API_KEY` is sent to that proxy as `x-goog-api-key`. The
  plugin never reads `.env`, `auth.json` or any other credential store itself; Hermes hands it the key.
- **Local effects:** reads no files, runs no shell commands or background processes, stores nothing.
- **Dependencies:** none beyond Hermes and its bundled `google` plugin (and `httpx`, which Hermes ships).
- **Default URL:** `http://localhost:4000/gemini` is only a placeholder default. Set your own.

## Compatibility

Requires Hermes `>=0.23.6` (the first release with the `google` plugin's native clients). Built against Hermes with the `google` plugin's `GeminiClient` / `GeminiNativeClient`. If a Hermes
update renames modules in that plugin, `_google_module()` is the one place to adjust.

## License

MIT
