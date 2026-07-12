# Observability — sending traces to Phoenix, Braintrust & Enprompta

The app is instrumented once with backend-agnostic OpenTelemetry (see
`tracing.py` and `ask()` in `worldcup.py`). Each question produces one trace:

```
chat_turn                     (the whole question)
└─ llm_call                   (one per model call; repeats on web-search pauses)
   ├─ llm.model_name, llm.provider
   ├─ llm.token_count.prompt / completion / total
   ├─ llm.stop_reason
   └─ web_search.calls
```

**There is no per-platform code change.** You choose *where* traces go with two
environment variables, then run a question. Swap platforms by swapping the vars.

    OTEL_EXPORTER_OTLP_ENDPOINT   # the collector URL (…/v1/traces is added for you)
    OTEL_EXPORTER_OTLP_HEADERS    # auth header(s), comma-separated key=value

Keys live only in git-ignored files — never commit them.

## Quick sanity check (no account, no network)
Print the trace straight to your terminal:

```bash
TRACE_TO_CONSOLE=1 python worldcup.py "who plays in the World Cup final?"
```

## Per-backend setup

The easy pattern: fill in one of the `otel/*.env` files (copy from the
`.example` templates), then load it and run:

```bash
set -a; . otel/braintrust.env; set +a      # load that backend's vars
python worldcup.py "who plays in the final?"
```

### Braintrust  (exact values confirmed)
```bash
export OTEL_EXPORTER_OTLP_ENDPOINT=https://api.braintrust.dev/otel
export OTEL_EXPORTER_OTLP_HEADERS="Authorization=Bearer <BRAINTRUST_API_KEY>, x-bt-parent=project_id:<PROJECT_ID>"
```
- API key: Braintrust → **Settings → API keys**.
- Project ID: open the project; it's in the URL / project settings.
- EU data plane: use `https://api-eu.braintrust.dev/otel`.
- View: your project's **Logs**.

### Arize Phoenix Cloud  (copy exact values from Phoenix — they're space-specific)
```bash
export OTEL_EXPORTER_OTLP_ENDPOINT=https://app.phoenix.arize.com/s/<your-space>
export OTEL_EXPORTER_OTLP_HEADERS="api_key=<PHOENIX_API_KEY>"
```
- Phoenix Cloud is per-**space**, so the exact endpoint (the `/s/<space>` part)
  and the header name are shown on Phoenix's own **Settings → "Send traces / OTEL"**
  page. Copy them from there rather than trusting this template.
- View: app.phoenix.arize.com.

### Enprompta  (internal product — confirm from its own docs)
Assuming it speaks OTLP, it's the same two variables:
```bash
export OTEL_EXPORTER_OTLP_ENDPOINT=<enprompta collector endpoint>
export OTEL_EXPORTER_OTLP_HEADERS="<enprompta auth header>"
```
- Find the endpoint + auth header in Enprompta's onboarding docs.
- If it is **not** plain OTLP, needs a different header scheme, or rejects the
  traces — that's a real friction-log entry. Don't guess an endpoint.

## The comparison (this is the Phase-1 deliverable)
Run the **same** questions through each backend so you're comparing identical data
in three UIs. Suggested set:

1. Simple: `"when is the World Cup final?"`
2. Multi-search (should trigger the pause/continue loop): `"summarize all four quarterfinal results"`
3. Follow-up (tests conversation history in interactive mode).

For each backend, note: did the nested `chat_turn → llm_call` show as one clean
trace? Were tokens, latency, web-search count and citations easy to find? What was
annoying vs. pleasant? Put the blunt "X was clearer in ___" lines in the friction log.
