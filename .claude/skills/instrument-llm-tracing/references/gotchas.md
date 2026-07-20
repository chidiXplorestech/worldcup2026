# Gotchas & patterns (learned the hard way)

## 1. Model "unknown", cost £0.00 — attribute-key mismatch

**Symptom:** traces arrive, but the model column says "unknown" and cost is 0.

**Cause:** the instrumentor and the backend disagree on the attribute name.
OpenInference auto-instrumentation writes `llm.model_name`; some backends
(Enprompta) compute cost from `gen_ai.request.model` / `llm.model`.

**Fix:** a tiny `SpanProcessor` that copies the model onto the alternate keys as
each span *starts*. `scripts/tracing.py` ships this as `StampModelName`; enable it
with `init_tracing(stamp_model="claude-opus-4-8")`.

```python
class StampModelName(SpanProcessor):
    def __init__(self, model): self._model = model
    def on_start(self, span, parent_context=None):
        span.set_attribute("gen_ai.request.model", self._model)
        span.set_attribute("llm.model", self._model)
```

**Why `on_start`, not `on_end`:** a span is immutable once ended. Setting an
attribute in `on_end` raises `TypeError`. Stamp it at the start.

**Real result from this project:** unknown / £0.00 → `claude-opus-4-8` / £0.1274
after the fix.

## 2. Verify at the console, never trust the dashboard first

Backends have ingestion lag and silently drop attributes they don't recognise, so
the dashboard is a slow and sometimes lying oracle. Before pointing at any
backend:

```bash
export TRACE_TO_CONSOLE=1
python your_app.py "one test question"
```

Read the printed span. You're checking for: a real model name, non-zero
`llm.token_count.*`, and your `input.value` / `output.value`. If it's wrong here,
it'll be wrong (and slower to notice) in the dashboard.

## 3. Guard tracing on the backend key (no import side effects)

If importing your app module turns tracing on, anything else that imports it — an
eval script, a second entrypoint, a test — inherits an exporter it didn't ask
for, and a missing key can even crash at import. Wrap backend setup:

```python
if os.environ.get("ENPROMPTA_API_KEY"):   # or whichever backend key
    tracer = init_tracing(...)
```

Instrumentation must never be able to crash the app it observes.

## 4. One trace per turn when the call site loops

If your call site loops — tool use, web search, Anthropic's `pause_turn` — wrap
the whole turn in one parent span and open a child span per model call, so a
multi-search turn reads as a single trace instead of a dozen orphans.

```python
with tracer.start_as_current_span("chat_turn") as turn:
    turn.set_attribute(SPAN_KIND, "CHAIN")
    turn.set_attribute(INPUT_VALUE, question)
    while True:
        with tracer.start_as_current_span("llm_call") as call:
            call.set_attribute(SPAN_KIND, "LLM")
            call.set_attribute(LLM_MODEL_NAME, MODEL)
            final = do_one_model_call()
            usage = final.usage
            call.set_attribute(LLM_TOKENS_PROMPT, usage.input_tokens)
            call.set_attribute(LLM_TOKENS_COMPLETION, usage.output_tokens)
        if final.stop_reason == "pause_turn":
            continue          # same turn, next child span
        break
    turn.set_attribute(OUTPUT_VALUE, answer)
```

Aside not about tracing but discovered alongside it: on `pause_turn`, resend the
paused assistant content and continue — do **not** append a `"Please continue."`
user turn. Claude reads that as "answer again" and you get duplicated answers.

## 5. Path A vs Path B — when to use which

- **Path A (auto-instrumentation)** — one line patches the SDK. Use it when a
  matching instrumentor exists and the call site is a plain `messages.create`.
  Fastest, least code, but you get whatever attributes the instrumentor chooses.
- **Path B (manual spans, the snippet above)** — you own the span tree and every
  attribute. Use it when the call site is custom (loops, sub-calls, streaming)
  and you want the trace to read cleanly. More code, full control.

You can combine them: auto-instrument the raw SDK calls, and add a manual parent
span for the turn to group them.
