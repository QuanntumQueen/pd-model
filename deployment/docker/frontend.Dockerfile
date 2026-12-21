# syntax=docker/dockerfile:1

# Сжимаем, nginx отдаёт готовый .gz
FROM alpine:3.22 AS build
WORKDIR /site
COPY frontend/index.html .
RUN gzip -k -9 index.html

# Итоговый образ: nginx без root
FROM nginxinc/nginx-unprivileged:stable-alpine
# Обновления безопасности Alpine, базовый образ отстаёт от них (Trivy)
USER root
RUN apk upgrade --no-cache
USER 101
ENV BACKEND_URL=http://backend:8000
COPY --from=build /site/ /usr/share/nginx/html/
COPY frontend/nginx.conf.template /etc/nginx/templates/default.conf.template
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s \
    CMD wget -qO- http://127.0.0.1:8080/healthz || exit 1
