FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends git curl ca-certificates ripgrep nodejs npm \
 && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir "git+https://github.com/microsoft/FreeHand@e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c" pytest==9.1.1

# The Windows host checks out with autocrlf, and bind-mounted files have a foreign owner.
RUN git config --system core.autocrlf true \
 && git config --system --add safe.directory '*'

# The release the pinned commit belongs to; check_update.py compares it with upstream.
LABEL freehand.version="0.1.6"

ENV FREEHAND_HOME=/freehand-home
ENTRYPOINT ["freehand"]
