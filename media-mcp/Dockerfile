# Media MCP server image (build context: media-mcp/). It is the only container that mounts the media library.
# The server code is copied in at build time, so edits made from the dev container
# take effect only after someone rebuilds this image.
FROM python:3.15-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv

# exiftool reads embedded capture dates for rename candidates.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libimage-exiftool-perl \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --gid 1000 media && useradd --uid 1000 --gid 1000 --no-create-home --shell /usr/sbin/nologin media

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY media_server/ ./media_server/
RUN uv sync --locked --no-dev

USER media
ENV MEDIA_MCP_TRANSPORT=streamable-http \
    MEDIA_MCP_HOST=0.0.0.0 \
    MEDIA_MCP_PORT=8000
EXPOSE 8000
CMD ["/app/.venv/bin/media-mcp"]
