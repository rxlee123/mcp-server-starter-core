import subprocess, threading, queue, json
from .engine import VERSION

INIT = dict(
    protocolVersion=VERSION,
    capabilities={},
    clientInfo=dict(name="starter-probe", version="1.0"),
)


def request(method, params=None, i=1):
    message = dict(jsonrpc="2.0", method=method, params=params or {})
    if i is not None:
        message["id"] = i
    return json.dumps(message).encode()


class Pipe:
    def __init__(self, command):
        self.command = command

    def __enter__(self):
        self.p = subprocess.Popen(
            self.command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        self.lines = queue.Queue(maxsize=32)

        def read():
            while True:
                line = self.p.stdout.readline(2097152)
                try:
                    self.lines.put_nowait(line)
                except queue.Full:
                    return
                if not line:
                    return

        self.reader = threading.Thread(target=read, daemon=True)
        self.reader.start()
        return self

    def __exit__(self, *exc):
        try:
            self.p.stdin.close()
        except BrokenPipeError:
            pass
        try:
            self.p.wait(timeout=1)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
        self.reader.join(timeout=1)
        self.p.stdout.close()

    def __call__(self, raw, notify=False):
        self.p.stdin.write(raw + b"\n")
        self.p.stdin.flush()
        if notify:
            return 202, None
        while True:
            line = json.loads(self.lines.get(timeout=4))
            if isinstance(line, dict) and "method" in line and "id" not in line:
                continue
            return 200, line
