# syntax=docker/dockerfile:1

# The image contains only the resolved runtime environment. Code and data are
# bind-mounted by dispatch, so the image can serve any converter revision.
FROM neurodebian:trixie

LABEL org.opencontainers.image.source="https://github.com/brain-bbqs/data-ingest-task-force"
LABEL org.opencontainers.image.description="Runtime for the Chang-lab partial-session BIDS BEP047 conversion."

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        ffmpeg \
        git \
        python3 \
        python3-pip \
        python3-venv \
    && rm -rf /var/lib/apt/lists/*

ENV VIRTUAL_ENV=/opt/venv \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python3 -m venv "${VIRTUAL_ENV}"
ENV PATH="${VIRTUAL_ENV}/bin:${PATH}"

COPY envs/pyproject.toml /tmp/build/pyproject.toml
RUN pip install "/tmp/build[test]" \
    && rm -rf /tmp/build

CMD ["python", "--version"]
