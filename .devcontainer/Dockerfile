# Dev container image for gmo_bot development
FROM mcr.microsoft.com/devcontainers/python:3.12-bookworm

ENV TZ=Asia/Tokyo

# Install system packages, Node.js, OpenAI Codex CLI, and uv
RUN apt-get update \
    && apt-get install -y curl ca-certificates gnupg \
    && curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y nodejs \
    && npm install -g @openai/codex \
    && curl -LsSf https://astral.sh/uv/install.sh | sh \
    && ln -s /root/.local/bin/uv /usr/local/bin/uv \
    && npm cache clean --force \
    && rm -rf /var/lib/apt/lists/*

# Ensure workspace directories exist
RUN mkdir -p /workspaces/gmo_bot/data/log \
    && mkdir -p /workspaces/gmo_bot/data/database/backups
