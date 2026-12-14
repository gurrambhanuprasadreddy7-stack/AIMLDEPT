# Sandbox image for the VEMU code-execution service.
#
# Build from the repository root:
#
#     docker build -t vemu-executor:latest backend/executor
#
# The executor starts this image with:
#   --network none --read-only --cap-drop ALL --security-opt no-new-privileges
#   --pids-limit 64 --memory <limit> --cpus 1
# and mounts only a per-submission temporary directory at /workspace.
#
# C, Python, and Java toolchains are included. Keep the image free of secrets,
# compilers that can reach the network at build time are not installed here.
FROM python:3.12-slim-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        gcc \
        libc6-dev \
        openjdk-17-jdk-headless \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONIOENCODING=utf-8 \
    PYTHONUTF8=1 \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8

WORKDIR /workspace

# The executor overrides the user with the host UID (or nobody for root).
# Keep a fallback non-root user for manual runs.
RUN useradd --create-home --uid 10001 sandbox
USER sandbox

CMD ["python3"]
