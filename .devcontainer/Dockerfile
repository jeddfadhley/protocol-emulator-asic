# Everything ./reproduce.sh needs, on the same Ubuntu as CI (ubuntu-24.04):
# Python 3.12 with test/requirements.txt, Icarus Verilog 12, Yosys,
# yosys-smtbmc and Yices (OSS CAD Suite), sigrok-cli and Node.js.
#
# GitHub Codespaces and VS Code build it from devcontainer.json. By hand,
# from the repository root:
#     docker build -f .devcontainer/Dockerfile -t pemu .
#     docker run --rm -it -v "$PWD":/work -w /work pemu ./reproduce.sh
FROM mcr.microsoft.com/devcontainers/base:ubuntu-24.04

# iverilog and sigrok-cli as CI installs them (test.yaml, sigrok.yaml);
# python3-dev and g++ build cocotb where pip has no wheel (arm64)
RUN apt-get update && export DEBIAN_FRONTEND=noninteractive \
    && apt-get install -y --no-install-recommends \
       python3 python3-venv python3-pip python3-dev g++ iverilog sigrok-cli nodejs make git curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Yosys, yosys-smtbmc and Yices: a dated OSS CAD Suite release (the formal
# job in CI uses the same suite through YosysHQ/setup-oss-cad-suite).
# Its bin/ goes at the END of PATH so Ubuntu's python3 and iverilog stay first.
ARG OSS_CAD_DATE=2026-11-01
ARG TARGETARCH
RUN arch=$([ "${TARGETARCH:-amd64}" = "arm64" ] && echo arm64 || echo x64) \
    && curl -fsSL "https://github.com/YosysHQ/oss-cad-suite-build/releases/download/${OSS_CAD_DATE}/oss-cad-suite-linux-${arch}-$(echo ${OSS_CAD_DATE} | tr -d -).tgz" \
       | tar -xz -C /opt \
    && /opt/oss-cad-suite/bin/yosys -V && /opt/oss-cad-suite/bin/yices-smt2 --version | head -1

# Python packages in a venv (Ubuntu 24.04 refuses system-wide pip installs)
COPY test/requirements.txt /tmp/requirements.txt
RUN python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir -r /tmp/requirements.txt markdown \
    && rm /tmp/requirements.txt
ENV PATH=/opt/venv/bin:$PATH:/opt/oss-cad-suite/bin

# The repository is mounted from outside, owned by another user: let git
# (used to pin sigrok's decoders) read it anyway
RUN git config --system --add safe.directory '*'
