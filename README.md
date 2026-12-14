# MCP Server Starter Core

<img src="assets/logo-400.png" alt="MCP Server Starter Core logo" width="96" height="96">

[![CI](https://github.com/rxlee123/mcp-server-starter-core/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/rxlee123/mcp-server-starter-core/actions/workflows/ci.yml)

A small Python 3.10+ MCP server you can read end to end. MIT, no third-party runtime dependencies. Run an actual stdio process and check five protocol expectations without a model account.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install . pytest
mcp-starter-core probe
python -m pytest -q
```

The probe checks initialization, ping and the tool, resource and prompt lists. It prints JSON and exits nonzero on failure. To check your own trusted process, run `mcp-starter-core probe python my_server.py`. For an MCP host use the absolute path to `.venv/bin/mcp-starter-core` with args `["serve-stdio"]`.

For cold-start and `tools/list` timings, run the standalone [MCP Stdio Health Probe CLI](https://gist.github.com/rxlee123/e3f600e66ce439f06cbd54da51618377) against a trusted local server.

## Glama listing

[![rxlee123/mcp-server-starter-core MCP server](https://glama.ai/mcp/servers/rxlee123/mcp-server-starter-core/badges/score.svg)](https://glama.ai/mcp/servers/rxlee123/mcp-server-starter-core)

Deploy or inspect the server from its Glama listing, or try it without installing anything in the [MCP Inspector](https://glama.ai/mcp/inspector).

## Official MCP Registry & Docker

Official MCP Registry ID: `io.github.rxlee123/mcp-server-starter-core` (v1.0.5). Run the published stdio server with Docker:

```sh
docker run --rm -i ghcr.io/rxlee123/mcp-server-starter-core:1.0.5
```

To connect this image to Claude Desktop, download the [MCP client config generator](https://gist.github.com/rxlee123/cfa4d60e3a15b285dba38f2f7d2155d0) and run `python3 mcp_client_config_gen.py --client claude --servers mcp-server-starter`. Merge the generated entry into `mcpServers`. The script also supports Cursor, VS Code, Windsurf and Cline.

## Add a tool in my_server.py

```python
from mcp_starter_core.engine import Action, notes, stdio

app = notes()
app.add('tool', Action('upper', 'Uppercase a note', ('text',), lambda text: text.upper()))
stdio(app)
```

Callbacks accept string keyword arguments by default and return text or a dictionary. Use `echo` for a plain string. To check object handling, call `echo_with_schema` with `{"value":{"count":2},"label":"case-1"}` and compare `structuredContent` with the arguments. The label is optional. Legacy unlabeled strings still return `structuredContent.text`. Call `health_check` for liveness and uptime or `server_capabilities` for supported protocol versions, features and the request size limit.

 The built-in `echo`, `notes://welcome` and `summarize` examples use no external data. Keep stdout reserved for newline-delimited JSON-RPC. This is the stateless 2025-06-18 subset, not a full SDK: no streaming, subscriptions, client callbacks or batch requests. The 1 MiB input limit includes the newline.

| Included | Free Core | $19 Pro Kit |
|---|---|---|
| MIT source, stdio, typed registries | Yes | Yes |
| Probe | 5 checks, JSON | 20-check profile, JSON + standalone HTML |
| Local Streamable HTTP JSON mode | — | Yes |
| Bearer/API key, quotas, health and metrics | — | Yes |
| Project generator, Dockerfile, CI, deployment guide | — | Yes |

[Get the MCP Server Production Starter Kit · $19 USD](https://rxlee3.gumroad.com/l/cjxqmp). Both editions are MIT. Pro is a one-time convenience bundle, not a requirement for commercial use. HTTP-only probe checks skip on stdio. The HTTP example needs a hardened deployment boundary. Independent, AI-assisted project; no official affiliation or warranty.

## Engineering Guide

[Check the same MCP tool contract over stdio and HTTP POST](docs/guides/mcp-server-production-contracts.md) · [Run the example](https://gist.github.com/rxlee123/544489eedc1ab6bcd2bac57947056627)

## Try it without installing anything

Try the same checks in your browser with the free [MCP Breaking-Change & Migration Diff](https://rxlee123.github.io/tools/mcp-migration-diff.html) page — no install, no upload, no account. It loads a local fixture you can edit and copies a ready-to-paste CI gate when you are done.

For a failed handshake, inspect the request and response together in the [MCP JSON-RPC Debugger](https://rxlee123.github.io/tools/mcp-jsonrpc-debugger.html) or [lint the JSONL trace offline with Python](https://gist.github.com/rxlee123/b56d9a56025f1196ecb3f33c78b92141).

## Related tools

Try the free [MCP Manifest Validator](https://rxlee123.github.io/tools/mcp-manifest-validator.html) in your browser to check a manifest before using it.

After adding a tool, check its `tools/list` entry for missing parameter descriptions and examples with the [MCP TDQS Scorer](https://rxlee123.github.io/tools/mcp-tdqs-scorer.html) or the [offline Python CLI](https://gist.github.com/rxlee123/2a8983b7045db001c60e654a8358eb1c).

Before scaling your server, estimate worker demand with [mcp_concurrency_audit.py](https://gist.github.com/rxlee123/141a40d74fc64af9a9d3bf39735cdded).
Try different worker counts in the [MCP Concurrency & Timeout Planner](https://rxlee123.github.io/tools/mcp-latency-concurrency-planner.html).

Other MIT cores:

- [agent-eval-core](https://github.com/rxlee123/agent-eval-core)
- [llm-cost-core](https://github.com/rxlee123/llm-cost-core)
- [mcp-guard-core](https://github.com/rxlee123/mcp-guard-core)
- [rag-eval-core](https://github.com/rxlee123/rag-eval-core)

[Compare all five kits](https://rxlee123.github.io/) or [buy the Complete 5-in-1 Suite Bundle for $39](https://rxlee3.gumroad.com/l/qklfjg).

The [7-in-1 All-Access Suite ($49)](https://rxlee3.gumroad.com/l/memccg) adds AgentTrace and PromptDiff. Save $80 compared with buying all seven kits separately.

[Free browser tool](https://rxlee123.github.io/tools/mcp-migration-diff.html) · [All free tools](https://rxlee123.github.io/tools/) · [Fixed-scope RannyX Engineering Studio services](https://rxlee123.github.io/#services)
