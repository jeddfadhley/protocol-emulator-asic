# The GPT programmer's container (XVENDOR-PREREG.md, "Isolation").
# Python 3.12 (the model and runner are standard library only) and the
# Codex CLI, pinned to the host's version, with codex-config.toml as its
# only settings. Nothing from the repository is copied in: the sandbox is
# mounted at run time, alone, with the Codex login file (read-only).
#   docker build -t chronium-xvendor-codex:0.177.3 stranger/xvendor
FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends nodejs npm ca-certificates \
    && npm install -g @openai/codex@0.177.3 && npm cache clean --force \
    && apt-get purge -y npm && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 1000 agent
USER agent
ENV HOME=/home/agent CODEX_HOME=/home/agent/.codex
RUN mkdir -p /home/agent/.codex
COPY codex-config.toml /opt/xvendor/config.toml
COPY proxy.py entry.sh /opt/xvendor/
