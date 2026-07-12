"""OpenTelemetry tracing setup for the 2026 World Cup assistant (Phase 1).

Backend-agnostic on purpose: this file knows *how* to emit traces, not *where*
to send them. The destination is chosen with standard OpenTelemetry environment
variables, so the same instrumentation can point at Arize Phoenix, Braintrust,
or Enprompta by changing env vars only - no code changes.

Common setups:

    # Arize Phoenix (running locally - see `python -m phoenix.server.main serve`)
    export OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:6006

    # Braintrust
    export OTEL_EXPORTER_OTLP_ENDPOINT=https://api.braintrust.dev/otel
    export OTEL_EXPORTER_OTLP_HEADERS="Authorization=Bearer <token>, x-bt-parent=project_id:<id>"

    # Quick local check with no backend at all - print spans to the terminal:
    export TRACE_TO_CONSOLE=1

If no endpoint and no console flag are set, tracing stays on but simply has
nowhere to export to (spans are created and dropped) - the app still runs
normally, so instrumentation never blocks the app.
"""

import os

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SimpleSpanProcessor,
)

# OpenInference semantic-convention attribute keys (what Phoenix reads to render
# LLM spans nicely). They are just strings, so we set them without pulling in an
# extra dependency - keeping the export plain OTLP for Braintrust/Enprompta too.
SPAN_KIND = "openinference.span.kind"
LLM_MODEL_NAME = "llm.model_name"
LLM_PROVIDER = "llm.provider"
LLM_TOKENS_PROMPT = "llm.token_count.prompt"
LLM_TOKENS_COMPLETION = "llm.token_count.completion"
LLM_TOKENS_TOTAL = "llm.token_count.total"
INPUT_VALUE = "input.value"
OUTPUT_VALUE = "output.value"

_tracer = None


def init_tracing(service_name: str = "worldcup-assistant"):
    """Set up the global tracer once and return it. Safe to call repeatedly."""
    global _tracer
    if _tracer is not None:
        return _tracer

    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))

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
