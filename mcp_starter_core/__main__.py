import argparse, json, sys
from .engine import notes, stdio
from .wire import Pipe, INIT, request


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["serve-stdio", "probe"])
    parser.add_argument("command", nargs=argparse.REMAINDER)
    a = parser.parse_args()
    if a.mode == "serve-stdio":
        return stdio(notes())
    results = {}
    with Pipe(
        a.command or [sys.executable, "-m", "mcp_starter_core", "serve-stdio"]
    ) as send:
        for i, (method, test) in enumerate(
            [
                (
                    "initialize",
                    lambda r: r["protocolVersion"] == INIT["protocolVersion"],
                ),
                ("ping", lambda r: r == {}),
                ("tools/list", lambda r: isinstance(r["tools"], list)),
                ("resources/list", lambda r: isinstance(r["resources"], list)),
                ("prompts/list", lambda r: isinstance(r["prompts"], list)),
            ],
            1,
        ):
            try:
                _, q = send(request(method, INIT if i == 1 else {}, i))
                results[method] = (
                    q["jsonrpc"] == "2.0" and q["id"] == i and test(q["result"])
                )
                if i == 1:
                    send(request("notifications/initialized", i=None), True)
            except Exception:
                results[method] = False
    print(json.dumps(results))
    return int(not all(results.values()))


if __name__ == "__main__":
    sys.exit(main())
