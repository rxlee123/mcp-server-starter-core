"""Stateless MCP request dispatch. Finish registration before starting workers."""

import json, sys, uuid, time
from dataclasses import dataclass
from typing import Callable

from . import __version__

VERSION = "2025-06-18"
SUPPORTED = ("2025-11-25", VERSION, "2025-03-26", "2024-11-05")
LIMIT = 1048576


@dataclass(frozen=True)
class Action:
    name: str
    description: str
    fields: tuple[str, ...]
    run: Callable[..., str | dict]
    schema: dict | None = None
    annotations: dict | None = None

    def accepts(self, args):
        if not isinstance(args, dict) or not set(self.fields) <= args.keys():
            return False
        properties = (self.schema or {}).get("properties", {})
        for key, value in args.items():
            if key not in self.fields and key not in properties:
                return False
            types = properties.get(key, {}).get("type", "string")
            if isinstance(types, str):
                types = [types]
            if isinstance(value, str) and "string" in types:
                continue
            if isinstance(value, dict) and "object" in types:
                continue
            return False
        return True


@dataclass(frozen=True)
class Resource:
    uri: str
    name: str
    read: Callable[[], str]


class Fault(Exception):
    pass


def text(value):
    if not isinstance(value, str):
        raise TypeError
    return {"type": "text", "text": value}


class Registry:
    def __init__(self):
        self.tools: dict[str, Action] = {}
        self.prompts: dict[str, Action] = {}
        self.resources: dict[str, Resource] = {}

    def add(self, kind: str, item: Action | Resource):
        table = {
            "tool": self.tools,
            "prompt": self.prompts,
            "resource": self.resources,
        }[kind]
        if kind == "resource":
            if not isinstance(item, Resource):
                raise TypeError
            key = item.uri
        else:
            if not isinstance(item, Action):
                raise TypeError
            key = item.name
        if not key or key in table:
            raise ValueError("Empty or duplicate registry key")
        table[key] = item

    def invoke(self, m, p):
        if m == "initialize":
            if (
                not isinstance(p.get("protocolVersion"), str)
                or not isinstance(p.get("capabilities"), dict)
                or not isinstance(p.get("clientInfo"), dict)
            ):
                raise Fault(-32602, "Invalid initialization")
            return dict(
                protocolVersion=p["protocolVersion"] if p["protocolVersion"] in SUPPORTED else VERSION,
                capabilities={"tools": {"listChanged": False}, "resources": {}, "prompts": {}},
                serverInfo=dict(name="starter", version=__version__),
            )
        if m == "ping":
            return {}
        if m == "tools/list":
            return {
                "tools": [
                    dict(
                        name=a.name,
                        description=a.description,
                        inputSchema=a.schema or dict(
                            type="object",
                            properties={f: {"type": "string", "description": f"Value for {f}."} for f in a.fields},
                            required=list(a.fields),
                            additionalProperties=False,
                        ),
                        annotations=a.annotations or dict(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False),
                    )
                    for a in self.tools.values()
                ]
            }
        if m == "resources/list":
            return {
                "resources": [
                    dict(name=r.name, uri=r.uri, mimeType="text/plain")
                    for r in self.resources.values()
                ]
            }
        if m == "resources/templates/list":
            return {"resourceTemplates": []}
        if m == "prompts/list":
            return {
                "prompts": [
                    dict(
                        name=a.name,
                        description=a.description,
                        arguments=[dict(name=f, required=True) for f in a.fields],
                    )
                    for a in self.prompts.values()
                ]
            }
        if m == "resources/read":
            uri = p.get("uri")
            if not isinstance(uri, str):
                raise Fault(-32602, "Expected URI")
            if uri not in self.resources:
                raise Fault(-32002, "Resource not found")
            return {
                "contents": [
                    dict(
                        uri=uri,
                        mimeType="text/plain",
                        text=text(self.resources[uri].read())["text"],
                    )
                ]
            }
        if m in ("tools/call", "prompts/get"):
            tool = m == "tools/call"
            name = p.get("name")
            args = p.get("arguments", {})
            a = (
                (self.tools if tool else self.prompts).get(name)
                if isinstance(name, str)
                else None
            )
            if not a or not a.accepts(args):
                raise Fault(-32602, "Check name and arguments against the advertised schema")
            if tool:
                try:
                    payload = a.run(**args)
                    if isinstance(payload, dict):
                        return dict(content=[text(json.dumps(payload))],
                                    structuredContent=payload, isError=False)
                    return dict(content=[text(payload)], structuredContent={"text": payload},
                                isError=False)
                except Exception:
                    return dict(content=[text("Tool failed")], isError=True)
            return dict(messages=[dict(role="user", content=text(a.run(**args)))])
        raise Fault(-32601, "Method not found")


def echo_with_schema(value, label=None):
    if label is None and isinstance(value, str):
        return value  # Preserve the original string response.
    return {"value": value, **({"label": label} if label is not None else {})}


def notes():
    app = Registry()
    started = time.monotonic()
    app.add("tool", Action(
        "echo",
        "Use for a plain-text stdio smoke test. Compare content[0].text and "
        "structuredContent.text with the original string, including whitespace. "
        "Do NOT use for JSON objects or labeled fixtures. Use echo_with_schema instead.",
        ("text",), lambda text: text,
        schema={
            "type": "object", "required": ["text"], "additionalProperties": False,
            "properties": {"text": {
                "type": "string", "maxLength": LIMIT, "examples": ["hello π"],
                "description": "Literal probe string, including empty text. No JSON parsing. "
                               "The entire UTF-8 request line must fit in 1 MiB.",
            }},
        },
    ))
    app.add("tool", Action(
        "health_check",
        "Use with no arguments for a liveness ping after startup. Returns status 'ok', "
        "uptimeSeconds since registry creation and the default protocolVersion as JSON "
        "in structuredContent and text. Do NOT use for feature discovery or limits. "
        "Use server_capabilities instead.",
        (), lambda: {"status": "ok", "protocolVersion": VERSION,
                     "uptimeSeconds": int(time.monotonic() - started)},
    ))
    app.add("tool", Action(
        "echo_with_schema",
        "Use to check JSON object round trips and optional label binding. Compare "
        "structuredContent.value and the supplied label with the input. Text mirrors "
        "the JSON result. Legacy unlabeled strings return structuredContent.text and "
        "literal text. Do NOT use for plain-text smoke tests. Use echo instead.",
        ("value",), echo_with_schema,
        schema={
            "type": "object", "required": ["value"], "additionalProperties": False,
            "properties": {
                "value": {
                    "type": ["object", "string"], "maxLength": LIMIT,
                    "description": "Send a JSON object with arbitrary nested fields. "
                                   "Legacy strings pass through without parsing. "
                                   "Keep the complete UTF-8 request within 1 MiB.",
                    "examples": [{"count": 2}],
                },
                "label": {
                    "type": "string", "maxLength": LIMIT, "examples": ["case-1"],
                    "description": "Optional case name copied verbatim, even if empty. "
                                   "Omit to leave the label out of the response.",
                },
            },
        },
    ))
    app.add("tool", Action(
        "server_capabilities",
        "Use with no arguments to configure a client before choosing features. Returns "
        "tools, resources and prompts flags, transport, supported protocolVersions and "
        "maxRequestBytes (including newline) as JSON in structuredContent and text. "
        "Do NOT use for uptime or liveness. Use health_check instead.",
        (), lambda: {"tools": True, "resources": True, "prompts": True,
                     "transport": "stdio", "protocolVersions": list(SUPPORTED),
                     "maxRequestBytes": LIMIT},
    ))
    app.add(
        "resource", Resource("notes://welcome", "Welcome", lambda: "Welcome to Notes")
    )
    app.add(
        "prompt",
        Action(
            "summarize",
            "Draft a summary request",
            ("topic",),
            lambda topic: "Summarize notes about " + topic,
        ),
    )
    return app


def error(i, code, message):
    return dict(jsonrpc="2.0", id=i, error=dict(code=code, message=message))


def invalid(_):
    raise ValueError


def dispatch(app: Registry, raw: bytes) -> dict | None:
    if len(raw) > LIMIT:
        return error(None, -32600, "Payload too large")
    try:
        q = json.loads(raw.decode("utf8"), parse_constant=invalid)
    except (ValueError, RecursionError):
        return error(None, -32700, "Parse error")
    if (
        not isinstance(q, dict)
        or q.get("jsonrpc") != "2.0"
        or not isinstance(q.get("method"), str)
        or ("id" in q and type(q["id"]) not in (str, int))
    ):
        return error(None, -32600, "Invalid request")
    if "id" not in q:
        return None
    i = q["id"]
    p = q.get("params", {})
    if not isinstance(p, dict):
        return error(i, -32602, "Expected object params")
    try:
        return dict(jsonrpc="2.0", id=i, result=app.invoke(q["method"], p))
    except Fault as exc:
        return error(i, *exc.args)
    except Exception:
        return error(i, -32603, "Internal error")


def log(**fields):
    print(
        json.dumps(dict(timestamp=time.time(), **fields)), file=sys.stderr, flush=True
    )


def stdio(app):
    stream = sys.stdin.buffer
    while raw := stream.readline(LIMIT + 1):
        reply = dispatch(app, raw)
        while len(raw) > LIMIT and not raw.endswith(b"\n"):
            raw = stream.readline(LIMIT + 1)
        log(
            transport="stdio",
            request_id=uuid.uuid4().hex,
            code=(reply or {}).get("error", {}).get("code", 0),
        )
        if reply is not None:
            print(json.dumps(reply), flush=True)
