# Build from the repo root: docker build -f web/Dockerfile .
FROM node:24-slim AS build
ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /app
# Manifests first. This layer stays cached until a package.json or the lockfile changes.
# One stage, because npm also installs some packages under web/node_modules.
COPY package.json package-lock.json ./
COPY web/package.json web/package.json
COPY packages/api-client/package.json packages/api-client/package.json
COPY packages/chess-core/package.json packages/chess-core/package.json
RUN npm ci --no-audit --no-fund

COPY packages/api-client packages/api-client
# Web imports chess-core source through transpilePackages.
COPY packages/chess-core packages/chess-core
COPY web web
# The /api rewrite is fixed at build time. Compose reaches the API at http://api:8000.
ARG API_URL=http://api:8000
# Standalone output bundles only the files the server needs.
RUN NEXT_OUTPUT=standalone API_URL=$API_URL npm run build -w @premove/web

FROM node:24-slim
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
WORKDIR /app
# The standalone tree mirrors the repo, so the server lives at web/server.js.
COPY --from=build --chown=node:node /app/web/.next/standalone ./
COPY --from=build --chown=node:node /app/web/.next/static web/.next/static
COPY --from=build --chown=node:node /app/web/public web/public
# Built-in non-root user of the node image.
USER node
EXPOSE 3000
CMD ["node", "web/server.js"]
