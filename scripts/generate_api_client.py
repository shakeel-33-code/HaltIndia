#!/usr/bin/env python3
"""Generate NomadGrid's small TypeScript transport surface from FastAPI OpenAPI.

Unsupported schema/operation shapes fail loudly. The generator stays deliberately small so the
repository has one reproducible API contract without introducing another generator dependency.
When the public API outgrows these supported shapes, replace this script with a reviewed,
permissively licensed OpenAPI generator rather than silently emitting incorrect clients.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "src"))

from nomadgrid.app import create_app  # noqa: E402

OUT_DIR = ROOT / "packages" / "api-client"
SCHEMA_PATH = OUT_DIR / "openapi.json"
CLIENT_PATH = OUT_DIR / "src" / "generated" / "client.ts"
HTTP_METHODS = ("get", "post", "put", "patch", "delete")


def ts_type(schema: dict[str, Any]) -> str:
    if "$ref" in schema:
        return str(schema["$ref"]).split("/")[-1]
    if "enum" in schema:
        values = schema["enum"]
        if not isinstance(values, list) or not values:
            raise ValueError(f"Unsupported OpenAPI enum: {schema}")
        return " | ".join(json.dumps(value) for value in values)
    if "anyOf" in schema:
        return " | ".join(ts_type(item) for item in schema["anyOf"])
    kind = schema.get("type")
    if kind == "null":
        return "null"
    if kind == "string":
        return "string"
    if kind in {"integer", "number"}:
        return "number"
    if kind == "boolean":
        return "boolean"
    if kind == "array":
        return f"Array<{ts_type(schema.get('items', {}))}>"
    if kind == "object" and not schema.get("properties"):
        return "Record<string, unknown>"
    raise ValueError(f"Unsupported OpenAPI schema: {schema}")


def render_model(name: str, schema: dict[str, Any]) -> str:
    if schema.get("type") != "object" or "enum" in schema:
        return f"export type {name} = {ts_type(schema)};"
    required = set(schema.get("required", []))
    lines = [f"export type {name} = {{"]
    for field, definition in schema.get("properties", {}).items():
        optional = "" if field in required else "?"
        lines.append(f"  {field}{optional}: {ts_type(definition)};")
    lines.append("};")
    return "\n".join(lines)


def method_name(operation_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "", operation_id)


def argument_name(parameter_name: str) -> str:
    pieces = re.split(r"[^A-Za-z0-9]+", parameter_name)
    first, *rest = [piece for piece in pieces if piece]
    candidate = first + "".join(piece[:1].upper() + piece[1:] for piece in rest)
    if candidate[:1].isdigit():
        candidate = f"value{candidate}"
    return candidate


def response_type(operation: dict[str, Any]) -> str:
    responses = operation.get("responses", {})
    success_codes = sorted(code for code in responses if str(code).startswith("2"))
    if not success_codes:
        raise ValueError(f"Operation has no 2xx response: {operation.get('operationId')}")
    response = responses[success_codes[0]]
    content = response.get("content", {})
    if not content:
        return "void"
    payload_schema = content.get("application/json", {}).get("schema")
    if payload_schema is None:
        raise ValueError(
            f"Only application/json responses are supported: {operation.get('operationId')}"
        )
    return ts_type(payload_schema)


def request_body_type(operation: dict[str, Any]) -> str | None:
    request_body = operation.get("requestBody")
    if request_body is None:
        return None
    payload_schema = request_body.get("content", {}).get("application/json", {}).get("schema")
    if payload_schema is None:
        raise ValueError(
            f"Only application/json request bodies are supported: {operation.get('operationId')}"
        )
    return ts_type(payload_schema)


def path_parameters(path_item: dict[str, Any], operation: dict[str, Any]) -> list[dict[str, Any]]:
    parameters = [*path_item.get("parameters", []), *operation.get("parameters", [])]
    return [parameter for parameter in parameters if parameter.get("in") == "path"]


def rendered_path(path: str, parameters: list[dict[str, Any]]) -> str:
    rendered = path
    for parameter in parameters:
        raw_name = str(parameter["name"])
        arg = argument_name(raw_name)
        rendered = rendered.replace(
            "{" + raw_name + "}", f"${{encodeURIComponent(String({arg}))}}"
        )
    if re.search(r"\{[A-Za-z_][A-Za-z0-9_]*\}", rendered):
        raise ValueError(f"Unresolved OpenAPI path parameter: {path}")
    return f"`{rendered}`" if parameters else json.dumps(path)


def render_method(path: str, path_item: dict[str, Any], verb: str, operation: dict[str, Any]) -> str:
    operation_id = operation.get("operationId")
    if not operation_id:
        raise ValueError(f"Operation missing operationId: {verb.upper()} {path}")
    operation_name = method_name(str(operation_id))
    parameters = path_parameters(path_item, operation)
    arguments: list[str] = []
    for parameter in parameters:
        schema = parameter.get("schema")
        if not isinstance(schema, dict):
            raise ValueError(f"Path parameter missing schema: {verb.upper()} {path}")
        arguments.append(f"{argument_name(str(parameter['name']))}: {ts_type(schema)}")

    body_type = request_body_type(operation)
    if body_type is not None:
        arguments.append(f"body: {body_type}")
    arguments.append("options: ApiRequestOptions = {}")

    result_type = response_type(operation)
    body_expression = "body" if body_type is not None else "undefined"
    url_expression = rendered_path(path, parameters)
    return (
        f"  {operation_name}({', '.join(arguments)}): Promise<{result_type}> {{\n"
        f"    return this.request<{result_type}>({json.dumps(verb.upper())}, "
        f"{url_expression}, {body_expression}, options);\n"
        "  }"
    )


def main() -> int:
    schema = create_app().openapi()
    SCHEMA_PATH.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    models: list[str] = []
    for name, definition in sorted(schema.get("components", {}).get("schemas", {}).items()):
        if name in {"HTTPValidationError", "ValidationError"}:
            continue
        models.append(render_model(name, definition))

    methods: list[str] = []
    for path, path_item in sorted(schema.get("paths", {}).items()):
        if not isinstance(path_item, dict):
            continue
        for verb in HTTP_METHODS:
            operation = path_item.get(verb)
            if operation is None:
                continue
            methods.append(render_method(path, path_item, verb, operation))

    output = "\n\n".join(
        [
            "// Generated by scripts/generate_api_client.py. Do not edit manually.",
            *models,
            """export type ApiRequestOptions = {
  headers?: Record<string, string>;
  signal?: AbortSignal;
};""",
            """export class NomadGridApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly body: unknown,
  ) {
    super(`NomadGrid API request failed: ${status}`);
    this.name = "NomadGridApiError";
  }
}""",
            """export class NomadGridApiClient {
  constructor(private readonly baseUrl: string) {}

  private async request<T>(
    method: string,
    path: string,
    body: unknown,
    options: ApiRequestOptions,
  ): Promise<T> {
    const headers: Record<string, string> = {
      Accept: "application/json",
      ...options.headers,
    };
    if (body !== undefined) headers["Content-Type"] = "application/json";

    const response = await fetch(`${this.baseUrl}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: options.signal,
    });
    if (!response.ok) {
      const contentType = response.headers.get("content-type") ?? "";
      const errorBody = contentType.includes("application/json")
        ? await response.json()
        : await response.text();
      throw new NomadGridApiError(response.status, errorBody);
    }
    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  }""",
            *methods,
            "}",
            "",
        ]
    )
    CLIENT_PATH.parent.mkdir(parents=True, exist_ok=True)
    CLIENT_PATH.write_text(output, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
