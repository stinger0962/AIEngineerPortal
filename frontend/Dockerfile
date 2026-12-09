# syntax=docker/dockerfile:1
FROM node:22-bookworm-slim AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM node:22-bookworm-slim AS builder
WORKDIR /app
ARG NEXT_PUBLIC_API_BASE_URL
ENV NEXT_PUBLIC_API_BASE_URL=$NEXT_PUBLIC_API_BASE_URL
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build && rm -rf /app/.next/cache

FROM node:22-bookworm-slim AS weights
WORKDIR /verified
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl && rm -rf /var/lib/apt/lists/*
COPY scripts/yang-training/fetch-portal-model.sh ./
RUN sh fetch-portal-model.sh /verified/model.gguf \
    && touch -d @0 /verified/model.gguf

FROM node:22-bookworm-slim AS lean-native
WORKDIR /build
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git cmake build-essential && rm -rf /var/lib/apt/lists/*
# The npm package ships this exact fork snapshot in a Git bundle. The
# upstream repository does not advertise the fork's commit.
COPY yang-runtime/package.json yang-runtime/package-lock.json ./
RUN npm ci --omit=optional --ignore-scripts --no-audit --no-fund \
    && echo 'e5fe1e400e4f4fc2483f82fa5df6d824d1fd9ad16650387dda47161e1a04d2fb  node_modules/node-llama-cpp/llama/gitRelease.bundle' | sha256sum -c - \
    && git clone node_modules/node-llama-cpp/llama/gitRelease.bundle source \
    && test "$(git -C source rev-parse HEAD)" = d2afcd547275f32b56fe217d5922f5d6e08f6a1f
COPY yang-runtime/scoped-infer.cpp ./
RUN cmake -S source -B target -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=OFF -DGGML_CPU_REPACK=OFF \
      -DLLAMA_CURL=OFF -DLLAMA_BUILD_TOOLS=OFF -DLLAMA_BUILD_EXAMPLES=ON -DLLAMA_BUILD_SERVER=OFF \
      -DLLAMA_BUILD_APP=OFF -DLLAMA_BUILD_TESTS=OFF \
    && cmake --build target --target llama-simple -j 4 \
    && mkdir /native \
    && cp -P target/bin/libllama*.so* target/bin/libggml*.so* /native/ \
    && cp source/LICENSE /native/LLAMA-LICENSE.txt \
    && g++ -std=c++17 -O2 -I source/include -I source/ggml/include scoped-infer.cpp -L /native \
      -Wl,-rpath,'$ORIGIN' -lllama -lggml -o /native/scoped-infer

FROM node:22-bookworm-slim AS runner
WORKDIR /app
# Wget is used by the existing Compose health check. Worker uses CPU only.
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates libgomp1 tini wget && rm -rf /var/lib/apt/lists/*
ENV NODE_ENV=production
ENV PORT=3000
ENV YANG_PRODUCTION=1
ENV YANG_NATIVE_EXECUTABLE=/app/yang-runtime/native/scoped-infer
ARG PORTAL_BUILD_SHA
ENV PORTAL_BUILD_SHA=$PORTAL_BUILD_SHA
COPY --link --chown=1000:1000 --from=builder /app/.next ./.next
COPY --from=builder /app/public ./public
COPY --from=builder /app/package.json ./package.json
COPY --link --from=deps /app/node_modules ./node_modules
COPY --link --from=lean-native /native ./yang-runtime/native
COPY --link --from=weights /verified/model.gguf ./yang-runtime/model.gguf
COPY yang-runtime/QWEN-MODEL-LICENSE.txt ./yang-runtime/QWEN-MODEL-LICENSE.txt
LABEL org.opencontainers.image.documentation="https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/91cad51170dc346986eccefdc2dd33a9da36ead9"
COPY scripts/yang-training/start-portal-with-yang.sh scripts/yang-training/serve-yang-session-local.mjs scripts/yang-training/yqwen-runtime.mjs scripts/yang-training/local-native-completion.mjs ./scripts/yang-training/
COPY scripts/yang-production-smoke.mjs ./scripts/yang-production-smoke.mjs
COPY src/app/toolkits/yang/session/session-core.ts ./src/app/toolkits/yang/session/session-core.ts
COPY src/app/toolkits/yang/lab/consult/topics.ts ./src/app/toolkits/yang/lab/consult/topics.ts
RUN install -d -o node -g node /app/.next/cache
USER node
EXPOSE 3000
ENTRYPOINT ["/usr/bin/tini","-g","--"]
CMD ["sh","/app/scripts/yang-training/start-portal-with-yang.sh"]
