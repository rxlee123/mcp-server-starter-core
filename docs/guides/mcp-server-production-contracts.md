# Check the same MCP tool contract over stdio and HTTP POST

A discovery probe passes. A client sends `{"text":2}` to a tool that advertises a string. One adapter rejects the call and another silently converts the number to `"2"`. A list of tool names cannot tell you which behavior a client will see.

## Give both transports one registry

In [MCP Server Starter Core](https://github.com/rxlee123/mcp-server-starter-core), `notes()` registers `echo` before serving requests. Its `Action` declares `("text",)` and returns the input unchanged. Core uses those fields to build `inputSchema` and check arguments. Every declared field is a required string. For nested or optional inputs, extend the schema generator and validator together.

Keep clocks, random IDs and logging outside the handler. Send one JSON message per stdout line and diagnostics to stderr. For HTTP, pass the original JSON bytes into the same `dispatch(app, raw)` function. Avoid converting argument types in the route.

## Replay a client conversation

Save [contract.py](https://gist.github.com/rxlee123/544489eedc1ab6bcd2bac57947056627) at the checkout root. Run `python3 contract.py` with Python 3.12. Expect `stdio passed` and `HTTP POST passed` plus local request logs. The same assertions run against a child process and a temporary loopback HTTP fixture.

1. Initialize with protocol `2025-06-18`, then send `notifications/initialized` without an ID. HTTP should return 202 with an empty body. Core’s pipe helper synthesizes that status for notifications. The next response ID catches a stray stdio reply.
2. Find `echo` by name in `tools/list`. Compare its full schema against an independent expectation, including `additionalProperties: false`.
3. Send missing, numeric and extra arguments separately. Each `tools/call` must echo the request ID with JSON-RPC error `-32602`. HTTP 200 alone tells you nothing about that error.
4. Repeat a valid call with distinct IDs. Expect identical text and `isError: false`. A handler exception instead produces a result with `isError: true` in Core. Test that path separately for fallible tools.

Core ships stdio. The companion adds a test-only JSON POST fixture. Keep it on loopback. For deployment use a maintained [Streamable HTTP transport](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports) with origin validation, authentication, body limits and timeouts. Run the conversation against that adapter too. This fixture does not exercise streaming or session resumption.

## Make a schema change fail CI

Commit the reviewed script alongside Core. After checkout and Python 3.12 setup on Ubuntu, run both steps without Python optimization.

```yaml
- run: python -m mcp_starter_core probe
- run: python contract.py
  timeout-minutes: 1
```

As a control, change the expected property type in the test to `integer`. The discovery probe still passes and the contract step fails. Restore `string` before merging. When adding a tool, write its expected schema from the client’s perspective. Deriving it from the live registry would let both sides drift together.

**Disclosure.** We maintain this free MIT project and sell the [$19 MCP Server Production Starter Kit](https://rxlee3.gumroad.com/l/cjxqmp) and the [$39 Complete 5-in-1 Suite Bundle](https://rxlee3.gumroad.com/l/qklfjg). The example requires no purchase. [Compare editions](https://rxlee123.github.io/). Written with AI assistance.
