from __future__ import annotations

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from nomadgrid.shared.config import Settings

_SENSITIVE_HEADERS = {
    "authorization",
    "cookie",
    "set-cookie",
    "x-razorpay-signature",
    "x-dev-auth-email",
    "x-dev-auth-subject",
}


def _server_request_hook(span: object, scope: dict[str, object]) -> None:
    del span
    headers = scope.get("headers")
    if not isinstance(headers, list):
        return
    # Explicitly avoid copying request header values into spans. This hook exists so
    # future instrumentation changes have a reviewed privacy boundary in one place.
    for raw_name, _raw_value in headers:
        if (
            isinstance(raw_name, bytes)
            and raw_name.decode(errors="ignore").lower() in _SENSITIVE_HEADERS
        ):
            continue


def configure_observability(app: FastAPI, settings: Settings) -> None:
    if not settings.otel_enabled:
        return

    resource = Resource.create({"service.name": settings.otel_service_name})
    provider = TracerProvider(resource=resource)
    if settings.otel_exporter_otlp_endpoint:
        exporter = OTLPSpanExporter(endpoint=settings.otel_exporter_otlp_endpoint)
        provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    FastAPIInstrumentor.instrument_app(app, server_request_hook=_server_request_hook)
    HTTPXClientInstrumentor().instrument()
    SQLAlchemyInstrumentor().instrument()
