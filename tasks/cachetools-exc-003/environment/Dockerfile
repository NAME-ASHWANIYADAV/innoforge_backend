# Agent environment: the repository at the recorded base commit, UNMODIFIED.
# (Per the participant guide, every task starts from a real commit where the
# existing suite passes; the feature does not exist upstream.)
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends git \
 && rm -rf /var/lib/apt/lists/*

# Fetch the pinned commit BY SHA, shallow, with retries: faster than a full
# clone, immune to upstream branch/tag rewrites, and a grading rerun must not
# fail on a transient network hiccup.
RUN git init /app \
 && cd /app \
 && git remote add origin https://github.com/tkem/cachetools \
 && for i in 1 2 3; do \
      git fetch --depth 1 origin c5de5137153b301933922e47bc70b598970e0627 && break; \
      sleep 10; \
    done \
 && git checkout --detach c5de5137153b301933922e47bc70b598970e0627

WORKDIR /app
RUN pip install --no-cache-dir -e . pytest==8.4.1
