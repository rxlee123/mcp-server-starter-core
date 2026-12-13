import json, sys, subprocess
import pytest
from mcp_starter_core import __version__
from mcp_starter_core.engine import notes, dispatch, LIMIT, Action, Resource
from mcp_starter_core.wire import request, INIT, Pipe


def test_structured_tool():
    app = notes()
    init = dispatch(app, request("initialize", INIT))["result"]
    assert init["serverInfo"]["version"] == "1.0.5"
    assert init["capabilities"]["tools"]["listChanged"] is False
    result = dispatch(app, request("tools/call", {"name": "health_check"}))["result"]
    assert result["isError"] is False
    assert isinstance(result["structuredContent"], dict)
    assert json.loads(result["content"][0]["text"]) == result["structuredContent"]


@pytest.mark.parametrize(
    "raw",
    [
        b"null",
        b"[]",
        b"{}",
        b"1",
        b'{"method":3}',
        b'{"jsonrpc":"1.0","method":"ping"}',
        b'{"jsonrpc":"2.0","method":"ping","id":true}',
        b" " * (LIMIT + 1),
    ],
    ids=[
        "null",
        "batch",
        "empty",
        "scalar",
        "method",
        "revision",
        "boolean",
        "oversize",
    ],
)
def test_invalid(raw):
    assert dispatch(notes(), raw)["error"]["code"] == -32600


@pytest.mark.parametrize("raw", [b"{", b"NaN", b"\xff", b"", b"false true"])
def test_parse(raw):
    assert dispatch(notes(), raw)["error"]["code"] == -32700


@pytest.mark.parametrize("i", [0, 1, -1, "abc", "", "π"])
def test_ping(i):
    assert dispatch(notes(), request("ping", i=i)) == {
        "id": i,
        "jsonrpc": "2.0",
        "result": {},
    }


@pytest.mark.parametrize("method", ["notifications/initialized", "ping", "unknown"])
def test_silent(method):
    assert dispatch(notes(), request(method, i=None)) is None


@pytest.mark.parametrize(
    "method,params,code",
    [
        ("initialize", {}, -32602),
        ("missing", {}, -32601),
        ("resources/read", {}, -32602),
        ("resources/read", {"uri": "bad"}, -32002),
        ("tools/call", {"name": "missing"}, -32602),
        ("tools/call", {"name": "echo"}, -32602),
        ("tools/call", {"name": "echo", "arguments": {"text": 42}}, -32602),
        (
            "prompts/get",
            {"name": "summarize", "arguments": {"topic": "x", "other": "y"}},
            -32602,
        ),
        ("prompts/get", {"name": []}, -32602),
        ("ping", [1], -32602),
    ],
)
def test_errors(method, params, code):
    assert dispatch(notes(), request(method, params))["error"]["code"] == code


@pytest.mark.parametrize(
    "m,p,field,expected",
    [
        ("initialize", INIT, "serverInfo", {"name": "starter", "version": __version__}),
        ("initialize", INIT, "protocolVersion", INIT["protocolVersion"]),
        ("resources/templates/list", {}, "resourceTemplates", []),
        (
            "tools/call",
            {"name": "echo", "arguments": {"text": "你好"}},
            "content",
            [{"type": "text", "text": "你好"}],
        ),
        (
            "resources/read",
            {"uri": "notes://welcome"},
            "contents",
            [
                dict(
                    text="Welcome to Notes",
                    mimeType="text/plain",
                    uri="notes://welcome",
                )
            ],
        ),
        (
            "prompts/get",
            {"name": "summarize", "arguments": {"topic": "CI"}},
            "messages",
            [
                dict(
                    role="user",
                    content=dict(type="text", text="Summarize notes about CI"),
                )
            ],
        ),
    ],
)
def test_success(m, p, field, expected):
    assert dispatch(notes(), request(m, p))["result"][field] == expected


@pytest.mark.parametrize("kind", ["tools", "prompts", "resources"])
def test_descriptors(kind):
    expected = 4 if kind == "tools" else 1
    assert len(dispatch(notes(), request(kind + "/list"))["result"][kind]) == expected


def test_tool_guidance():
    tools = dispatch(notes(), request("tools/list"))["result"]["tools"]
    pairs = {"echo": "echo_with_schema", "health_check": "server_capabilities"}
    pairs.update({v: k for k, v in pairs.items()})
    assert {t["name"] for t in tools} == set(pairs)
    for tool in tools:
        description = tool["description"]
        assert description.startswith("Use ") and "Do NOT use" in description
        assert f"Use {pairs[tool['name']]} instead." in description
        assert "structuredContent" in description
        schema = tool["inputSchema"]
        assert schema["additionalProperties"] is False
        for field in schema["properties"].values():
            assert isinstance(field["description"], str) and field["description"].strip()
            assert field["maxLength"] == LIMIT


@pytest.mark.parametrize("args", [{"value": {}}, {"value": {"a": [1]}, "label": "case"},
                                  {"value": "legacy", "label": ""}])
def test_schema_round_trip(args):
    params = {"name": "echo_with_schema", "arguments": args}
    result = dispatch(notes(), request("tools/call", params))["result"]
    assert result["structuredContent"] == json.loads(result["content"][0]["text"]) == args


@pytest.mark.parametrize("args", [{"label": "missing"}, {"value": []}, {"value": {}, "label": 1},
                                  {"value": "ok", "extra": "x"}])
def test_schema_rejects_invalid_arguments(args):
    params = {"name": "echo_with_schema", "arguments": args}
    assert dispatch(notes(), request("tools/call", params))["error"]["code"] == -32602


def test_legacy_echo_and_discovery():
    app = notes()
    params = {"name": "echo_with_schema", "arguments": {"value": "old"}}
    result = app.invoke("tools/call", params)
    assert result["structuredContent"] == {"text": "old"}
    assert result["content"][0]["text"] == "old"
    health = app.invoke("tools/call", {"name": "health_check"})["structuredContent"]
    caps = app.invoke("tools/call", {"name": "server_capabilities"})["structuredContent"]
    assert health["uptimeSeconds"] >= 0
    assert health["protocolVersion"] in caps["protocolVersions"]
    assert caps["maxRequestBytes"] == LIMIT


def test_duplicate():
    app = notes()
    with pytest.raises(ValueError):
        app.add("tool", app.tools["echo"])


def test_callback_errors():
    app = notes()
    app.add("tool", Action("oops", "", (), lambda: 1 / 0))
    app.add("resource", Resource("notes://oops", "oops", lambda: 1 / 0))
    assert dispatch(app, request("tools/call", {"name": "oops"}))["result"]["isError"]
    assert (
        dispatch(app, request("resources/read", {"uri": "notes://oops"}))["error"][
            "code"
        ]
        == -32603
    )


def test_live_stdio():
    with Pipe([sys.executable, "-m", "mcp_starter_core", "serve-stdio"]) as send:
        assert (
            send(request("initialize", INIT))[1]["result"]["capabilities"]["tools"]
            == {"listChanged": False}
        )
        send(request("notifications/initialized", i=None), True)
        assert send(request("ping"))[1]["result"] == {}
