"""Backend-agnostic OpenTelemetry tracing setup for an LLM app.

Drop this file into a project, call `init_tracing()` once at startup, then either
let auto-instrumentation emit spans (Path A) or wrap your call site in spans
(Path B, see the `ask()` example in references/gotchas.md).

This file knows *how* to emit traces, not *where* to send them. The destination
is chosen with standard OpenTelemetry environment variables, so the same code
can point at Arize Phoenix, Braintrust, Enprompta, or any OTLP collector by
changing env vars only — no code changes.

    # Verify locally first (prints spans to the terminal, no backend needed):
    export TRACE_TO_CONSOLE=1

    # Then point at a backend (see references/backends.md for exact values):
    export OTEL_EXPORTER_OTLP_ENDPOINT=<collector endpoint>
    export OTEL_EXPORTER_OTLP_HEADERS="<auth header, e.g. Authorization=Bearer ...>"

If no endpoint and no console flag are set, tracing stays on but has nowhere to
export to (spans are created and dropped) — the app still runs normally, so
instrumentation never blocks the app.
"""

import os

from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SimpleSpanProcessor,
)

# OpenInference semantic-convention attribute keys — the names observability
# tools read to render an LLM span nicely. They are just strings, so we set them
# without an extra dependency, keeping the export plain OTLP for any backend.
SPAN_KIND = "openinference.span.kind"
LLM_MODEL_NAME = "llm.model_name"
LLM_PROVIDER = "llm.provider"
LLM_TOKENS_PROMPT = "llm.token_count.prompt"
LLM_TOKENS_COMPLETION = "llm.token_count.completion"
LLM_TOKENS_TOTAL = "llm.token_count.total"
INPUT_VALUE = "input.value"
OUTPUT_VALUE = "output.value"

_tracer = None


class StampModelName(SpanProcessor):
    """Stamp the model name under the keys some backends expect.

    Why this exists: auto-instrumentation emits `llm.model_name`, but some
    backends read `gen_ai.request.model` / `llm.model` to compute cost and show
    the model. When they disagree, the dashboard shows "model: unknown" and a
    cost of 0. This copies the model onto the alternate keys.

    IMPORTANT: stamp in `on_start`, NOT `on_end`. A span is read-only once it has
    ended — mutating it there raises TypeError. Only enable this if your backend
    actually shows the model as unknown; it is harmless but unnecessary otherwise.
    """

    def __init__(self, model: str):
        self._model = model

    def on_start(self, span, parent_context: Context | None = None) -> None:
        span.set_attribute("gen_ai.request.model", self._model)
        span.set_attribute("llm.model", self._model)

    def on_end(self, span) -> None:  # noqa: D401 - required no-op
        pass

    def shutdown(self) -> None:
        pass

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True


def init_tracing(service_name: str = "llm-app", stamp_model: str | None = None):
    """Set up the global tracer once and return it. Safe to call repeatedly.

    stamp_model: pass your model id (e.g. "claude-opus-4-8") ONLY if your backend
    shows the model as "unknown" — see StampModelName above.
    """
    global _tracer
    if _tracer is not None:
        return _tracer

    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))

    if stamp_model:
        provider.add_span_processor(StampModelName(stamp_model))

    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT")
    if endpoint:
        # OTLPSpanExporter() reads OTEL_EXPORTER_OTLP_ENDPOINT / _HEADERS from the
        # environment itself, so swapping backends never touches this file.
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter,
        )

        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))

    if os.environ.get("TRACE_TO_CONSOLE") == "1":
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))

    trace.set_tracer_provider(provider)
    _tracer = trace.get_tracer(__name__)
    return _tracer
