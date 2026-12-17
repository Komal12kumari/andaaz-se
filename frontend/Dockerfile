# Build from the repository root (docker compose does this).
FROM node:22-slim AS build
WORKDIR /build/frontend
ENV NEXT_TELEMETRY_DISABLED=1
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
# Empty means "same origin": the browser calls /api on whatever host served the page. It is baked in at build time.
ARG NEXT_PUBLIC_API_URL=""
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL NEXT_OUTPUT=standalone
RUN npm run build

FROM node:22-slim
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
WORKDIR /srv
# The Turbopack root is the repository root, so the standalone server is nested under frontend/.
COPY --from=build --chown=node:node /build/frontend/.next/standalone ./
COPY --from=build --chown=node:node /build/frontend/.next/static ./frontend/.next/static
COPY --from=build --chown=node:node /build/frontend/public ./frontend/public
USER node
EXPOSE 3000
CMD ["node", "frontend/server.js"]
