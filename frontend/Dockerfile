# syntax=docker/dockerfile:1
# ---- build the SPA ---------------------------------------------------------------------------
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# Leave empty to call the API on the same origin (nginx proxies /api to the backend).
ARG VITE_API_BASE_URL=""
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
RUN npm run build

# ---- serve with nginx -----------------------------------------------------------------------
FROM nginx:1.27-alpine
ENV BACKEND_URL=http://backend:8000
# nginx variable sent as X-Forwarded-For. Behind your own load balancer use '$proxy_add_x_forwarded_for'.
ENV CLIENT_IP_HEADER=\$remote_addr
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=5 \
  CMD wget -q --spider http://127.0.0.1/ || exit 1
