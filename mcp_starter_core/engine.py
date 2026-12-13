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
            if (
                not a
                or not isinstance(args, dict)
                or set(args) != set(a.fields)
                or not all(isinstance(v, str) for v in args.values())
            ):
                raise Fault(-32602, "Check name and required string arguments")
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


def notes():
    app = Registry()
    app.add("tool", Action("echo", "Preview a note", ("text",), lambda text: text))
    app.add("tool", Action("health_check", "Report server health and protocol version.", (), lambda: {"status": "ok", "protocolVersion": VERSION}, schema={"type": "object", "properties": {}, "additionalProperties": False}, annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}))
    app.add("tool", Action("echo_with_schema", "Echo a JSON value with an optional label.", ("value",), lambda value: value, schema={"type": "object", "properties": {"value": {"type": "string", "description": "JSON text or plain text to echo."}, "label": {"type": "string", "description": "Optional label for the echoed value."}}, "required": ["value"], "additionalProperties": False}, annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}))
    app.add("tool", Action("server_capabilities", "List implemented MCP protocol capabilities.", (), lambda: {"tools": True, "resources": True, "prompts": True, "transport": "stdio"}, schema={"type": "object", "properties": {}, "additionalProperties": False}, annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}))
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
