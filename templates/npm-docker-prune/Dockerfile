# syntax=docker/dockerfile:1.19

FROM node:26-bookworm-slim AS base
WORKDIR /app

FROM base AS prune
RUN --mount=type=cache,target=/root/.npm \
    npm install --global --ignore-scripts --no-audit --no-fund turbo@2.11.14
COPY . .
ENV DO_NOT_TRACK=1
RUN turbo prune @example/web --docker --out-dir /out

FROM base AS manifests
COPY --link --from=prune /out/json/ ./

FROM manifests AS build-dependencies
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund

FROM build-dependencies AS build
COPY --link --from=prune /out/full/ ./
RUN npm run build --workspace @example/web

FROM manifests AS production-dependencies
RUN --mount=type=cache,target=/root/.npm npm ci --omit=dev --no-audit --no-fund

FROM base AS runtime
ENV NODE_ENV=production
COPY --link --from=production-dependencies /app/ ./
COPY --link --from=prune /out/full/packages/ ./packages/
COPY --link --from=build /app/apps/web/dist/ ./apps/web/dist/
USER node
EXPOSE 8080
CMD ["node", "apps/web/dist/server.cjs"]
