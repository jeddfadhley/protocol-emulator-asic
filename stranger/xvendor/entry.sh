#!/bin/sh
# The container's entry: the image's Codex settings (codex-config.toml) are
# copied into CODEX_HOME at every start, so no host settings are ever used;
# then the command (codex exec ...) runs.
set -e
cp /opt/xvendor/config.toml "$CODEX_HOME/config.toml"
exec "$@"
