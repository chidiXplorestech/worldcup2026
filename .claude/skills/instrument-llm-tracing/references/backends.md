# Backend configs

Each backend is chosen with the same two OpenTelemetry env vars. Copy the exact
endpoint/header from the backend's own "Send traces / OTEL" settings page — the
values below are the shape, not always the literal string. Verify with
`TRACE_TO_CONSOLE=1` first (see SKILL.md step 4).

| Backend | Path A helper | Model shows up out of the box? |
|---|---|---|
| Arize Phoenix | `arize-phoenix-otel` `register(auto_instrument=True)` | Yes — richest out of the box (model, cost, tokens auto) |
| Braintrust | `braintrust.auto_instrument()` + `init_logger()` | Yes — easiest setup (≈2 lines) |
| Enprompta | plain OTLP endpoint + Bearer key | Needs the model-name stamp fix (see gotchas.md) |

---

## Arize Phoenix (Cloud)

Phoenix Cloud is per-space — copy the exact endpoint (with the `/s/<space>` part)
and header name from Phoenix → Settings → "Send traces / OTEL".

```bash
export OTEL_EXPORTER_OTLP_ENDPOINT=https://app.phoenix.arize.com/s/<your-space>
export OTEL_EXPORTER_OTLP_HEADERS="api_key=<PHOENIX_API_KEY>"
```

Path A (recommended for Phoenix): let Phoenix wire the exporter and turn on
auto-instrumentation for you.

```python
from phoenix.otel import register
register(project_name="my-app", auto_instrument=True)  # reads the env vars above
```

Local Phoenix instead of Cloud: `python -m phoenix.server.main serve`, then
`export OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:6006` and no header.

---

## Braintrust

```bash
export OTEL_EXPORTER_OTLP_ENDPOINT=https://api.braintrust.dev/otel
export OTEL_EXPORTER_OTLP_HEADERS="Authorization=Bearer <BRAINTRUST_API_KEY>, x-bt-parent=project_id:<PROJECT_ID>"
```

Note the second header piece `x-bt-parent=project_id:<PROJECT_ID>` — Braintrust
routes spans to a project by it; without it traces land nowhere obvious.

Path A: `braintrust.auto_instrument()` then `braintrust.init_logger(project="...")`.

---

## Enprompta

Internal OTLP collector, Bearer-key auth:

```bash
export OTEL_EXPORTER_OTLP_ENDPOINT=https://enprompta.com/api/ingest/otlp/v1/traces
export OTEL_EXPORTER_OTLP_HEADERS="Authorization=Bearer <ENPROMPTA_API_KEY>"
```

Two known issues to plan around:

- **Model "unknown" / cost £0.00.** Enprompta reads `gen_ai.request.model`, but
  OpenInference emits `llm.model_name`. Pass `stamp_model="<your-model>"` to
  `init_tracing()` (uses `StampModelName`) to stamp the key it wants. Verify at
  the console that `gen_ai.request.model` is present before checking the
  dashboard.
- **AI-judge evals + Anthropic.** Enprompta's built-in AI graders route Anthropic
  models through OpenAI and 404 on every row. Tracing is unaffected; this only
  bites the Evaluations feature. Log it, don't fight it.

---

## Any other OTLP backend (generic fallback)

The exporter is vendor-neutral. Point it at any OTLP/HTTP collector:

```bash
export OTEL_EXPORTER_OTLP_ENDPOINT=<collector-url>
export OTEL_EXPORTER_OTLP_HEADERS="<header-key>=<value>"   # if the collector needs auth
```

If a collector rejects the traces, check: (1) endpoint expects `/v1/traces`
suffix or not, (2) header syntax is `key=value` comma-separated (OTel format),
(3) it accepts HTTP/protobuf (this setup uses `-proto-http`, not gRPC).
