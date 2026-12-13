FROM python:3.12-slim
LABEL org.opencontainers.image.source="https://github.com/rxlee123/mcp-server-starter-core" \
      io.modelcontextprotocol.server.name="io.github.rxlee123/mcp-server-starter-core"
WORKDIR /app
COPY pyproject.toml README.md ./
COPY mcp_starter_core ./mcp_starter_core
RUN pip install --no-cache-dir --no-deps . && adduser --disabled-login --gecos "" mcp && chown -R mcp:mcp /app
USER mcp
ENTRYPOINT ["python", "-m", "mcp_starter_core", "serve-stdio"]
