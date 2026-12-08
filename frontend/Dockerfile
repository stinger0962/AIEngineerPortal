FROM node:22-bookworm-slim AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
WORKDIR /app/yang-runtime
COPY yang-runtime/package.json yang-runtime/package-lock.json ./
RUN npm ci --omit=optional --ignore-scripts --no-audit --no-fund

FROM node:22-bookworm-slim AS builder
WORKDIR /app
ARG NEXT_PUBLIC_API_BASE_URL
ENV NEXT_PUBLIC_API_BASE_URL=$NEXT_PUBLIC_API_BASE_URL
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:22-bookworm-slim AS weights
WORKDIR /verified
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl && rm -rf /var/lib/apt/lists/*
COPY scripts/yang-training/fetch-portal-model.sh ./
RUN sh fetch-portal-model.sh /verified/model.gguf

FROM node:22-bookworm-slim AS runner
WORKDIR /app
# Wget is used by the existing Compose health check. Worker uses CPU only.
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates libgomp1 tini wget && rm -rf /var/lib/apt/lists/*
ENV NODE_ENV=production
ENV PORT=3000
ENV YANG_PRODUCTION=1
ENV YANG_LLAMA_MODULE=/app/yang-runtime/node_modules/node-llama-cpp/dist/index.js
COPY --from=builder /app/.next ./.next
COPY --from=builder /app/public ./public
COPY --from=builder /app/package.json ./package.json
COPY --from=deps /app/node_modules ./node_modules
COPY --from=deps /app/yang-runtime/node_modules ./yang-runtime/node_modules
COPY --from=weights /verified/model.gguf ./yang-runtime/model.gguf
COPY yang-runtime/QWEN-MODEL-LICENSE.txt ./yang-runtime/QWEN-MODEL-LICENSE.txt
LABEL org.opencontainers.image.documentation="https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/91cad51170dc346986eccefdc2dd33a9da36ead9"
COPY scripts/yang-training/start-portal-with-yang.sh scripts/yang-training/serve-yang-session-local.mjs scripts/yang-training/yqwen-runtime.mjs ./scripts/yang-training/
COPY src/app/toolkits/yang/session/session-core.ts ./src/app/toolkits/yang/session/session-core.ts
COPY src/app/toolkits/yang/lab/consult/topics.ts ./src/app/toolkits/yang/lab/consult/topics.ts
RUN mkdir -p /app/.next/cache && chown -R node:node /app/.next
USER node
EXPOSE 3000
ENTRYPOINT ["/usr/bin/tini","-g","--"]
CMD ["sh","/app/scripts/yang-training/start-portal-with-yang.sh"]
