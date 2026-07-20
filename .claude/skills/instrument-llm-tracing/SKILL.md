---
name: instrument-llm-tracing
description: >-
  Add backend-agnostic OpenTelemetry tracing to an LLM or AI app so every model
  call, tool call, token count, and cost shows up in an observability tool
  (Arize Phoenix, Braintrust, Enprompta, or any OTLP backend) — switchable by
  environment variables alone, with no code changes to move between backends.
  Use this whenever the user wants to "instrument", "add tracing", "add
  observability", "add telemetry", "see what my agent is doing", "send traces to
  Phoenix / Braintrust / Enprompta", debug why a backend shows a model as
  "unknown" or cost as zero, or wire an AI app into any OpenTelemetry / OTLP
  collector — even if they don't say the word "OpenTelemetry".
---

# Instrument an LLM app with backend-agnostic tracing

## What this gives you

Tracing turns an app from a black box into something you can watch: each request
becomes a **trace**, each model or tool call a **span**, with the prompt,
response, token counts, latency, and (on most backends) cost attached. The trick
is to instrument **once** and stay backend-agnostic — the code emits standard
OpenTelemetry (OTel) spans and decides *where* to send them purely from
environment variables. That way pointing at Phoenix vs Braintrust vs Enprompta is
a config change, never a code change, so you can benchmark backends on the same
traces.

## The mental model

- **OTel SDK** creates spans and batches them.
- An **OTLP HTTP exporter** ships them to a collector. It reads
  `OTEL_EXPORTER_OTLP_ENDPOINT` and `OTEL_EXPORTER_OTLP_HEADERS` from the
  environment itself, so the destination lives in env vars, not code.
- **OpenInference semantic conventions** are the attribute names
  (`llm.model_name`, `llm.token_count.*`, `input.value`, …) that observability
  tools read to render an LLM span nicely instead of as a generic span.

There are two ways to produce those spans; pick one:

- **Path A — auto-instrumentation** (fastest): a library patches your LLM SDK and
  emits spans for you. Best when a matching instrumentor exists (e.g.
  `openinference-instrumentation-anthropic`, `-openai`).
- **Path B — manual spans** (most control): you wrap your call site in
  `tracer.start_as_current_span(...)` and set attributes yourself. Best when the
  call site does something custom (a tool/pause loop, multiple sub-calls per
  turn) that you want to read as one clean trace.

`scripts/tracing.py` is a ready-to-copy Path B setup. For Path A, see
`references/backends.md`.

## Do this

1. **Find the single call site.** Locate the one function that actually calls the
   model (often named `ask`, `chat`, `run`, `complete`). Instrument there, not
   scattered everywhere — one well-placed span per turn beats ten noisy ones.

2. **Install the pieces.**
   ```
   pip install opentelemetry-sdk opentelemetry-exporter-otlp-proto-http
   # Path A only, e.g. for Anthropic:
   pip install openinference-instrumentation-anthropic
   ```

3. **Drop in the tracer.** Copy `scripts/tracing.py` into the project, call
   `init_tracing()` once at startup, and either let auto-instrumentation run
   (Path A) or wrap the call site in spans (Path B — see the example at the
   bottom of that file's docstring, and `ask()` patterns in
   `references/gotchas.md`).

4. **Verify locally BEFORE touching a real backend.** Set `TRACE_TO_CONSOLE=1`
   and run one request. You want to see a span print with the *right* attributes
   — especially a real model name and non-zero token counts. This 30-second step
   catches the mapping bugs that otherwise show up as "model: unknown / cost:
   £0.00" in the dashboard an hour later. Never trust a backend to tell you the
   instrumentation is correct; confirm it at the console first.

5. **Point at a backend by setting env vars only.** Copy the exact endpoint and
   header for your backend from `references/backends.md`, export them, and re-run.
   Moving to a different backend later is just different env vars.

6. **Guard on the key.** Wrap backend setup in `if os.environ.get("<KEY>"):` so
   the app runs identically with tracing off. Instrumentation must never be able
   to crash the app it observes.

## Watch out for (hard-won gotchas)

These are the things that silently waste an afternoon. Full detail with code is
in `references/gotchas.md`; the headlines:

- **Model shows as "unknown", cost shows as £0.** The backend is reading a
  different attribute key than your instrumentor emits (classic:
  auto-instrumentation writes `llm.model_name`, but the backend wants
  `gen_ai.request.model`). Fix with a tiny `SpanProcessor` that stamps the model
  in `on_start` — **not `on_end`**, where spans are read-only and mutating them
  raises `TypeError`.
- **Verify at the console, not the dashboard.** Ingestion lag and silent
  attribute drops make the dashboard a slow, lying oracle. `TRACE_TO_CONSOLE=1`
  is the source of truth.
- **Import side effects.** If importing your app module turns tracing on, an
  eval or a second entrypoint inherits it unexpectedly. Guard tracing setup on
  the backend key so import stays inert.
- **One trace per turn.** If the call site loops (tool use, `pause_turn`), make
  the loop a single parent span with child spans per model call, so a
  multi-search turn reads as one trace instead of many disconnected ones.

## Backends

`references/backends.md` has copy-paste env vars and the setup line for **Arize
Phoenix**, **Braintrust**, and **Enprompta**, plus a generic OTLP fallback for
any other collector. Read the section for the backend you're targeting.
