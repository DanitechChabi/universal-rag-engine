# syntax=docker/dockerfile:1
# Image « tout-en-un » du mode hébergé (ADR-0045) : PostgreSQL 16, Qdrant, API, worker et interface web
# dans un seul conteneur, pour un hébergeur qui n'accepte qu'une application (ex. offre gratuite d'Altare).
# Construite depuis la racine du dépôt : docker build -f infrastructure/docker/hosted.Dockerfile .
# Les modèles d'analyse (≈ 1,2 Go) sont téléchargés au premier démarrage dans le dossier de données,
# empreintes vérifiées ; ils ne sont pas dans l'image.
# Derrière un proxy d'entreprise : --secret id=extra_ca,src=<certificat de l'autorité du proxy>
# (il ne sert qu'aux téléchargements de la construction et ne reste pas dans l'image).
ARG PYTHON_IMAGE=python:3.12-slim-bookworm
ARG NODE_IMAGE=node:22-bookworm-slim
ARG QDRANT_IMAGE=qdrant/qdrant:v1.15.4

FROM ${NODE_IMAGE} AS web
WORKDIR /src
COPY pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/web/package.json apps/web/
RUN --mount=type=secret,id=extra_ca \
    if [ -s /run/secrets/extra_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/extra_ca; fi \
    && npm install -g pnpm@10.28.0 \
    && pnpm install --frozen-lockfile --filter ./apps/web
COPY apps/web apps/web
RUN pnpm --filter ./apps/web build

FROM ${PYTHON_IMAGE} AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/opt/urag
WORKDIR /src
COPY pyproject.toml uv.lock ./
COPY core core
COPY connectors connectors
COPY services services
RUN --mount=type=secret,id=extra_ca \
    if [ -s /run/secrets/extra_ca ]; then export PIP_CERT=/run/secrets/extra_ca SSL_CERT_FILE=/run/secrets/extra_ca; fi \
    && pip install --no-cache-dir uv==0.11.32 \
    && uv sync --frozen --no-dev --no-editable --package urag-desktop

FROM ${QDRANT_IMAGE} AS qdrant

# Bibliothèque pg-sans-root (voir hosted-entrypoint.sh) : compilée ici, seul le .so reste dans l'image.
FROM ${PYTHON_IMAGE} AS shim
RUN --mount=type=secret,id=extra_ca \
    if [ -s /run/secrets/extra_ca ]; then \
      cp /run/secrets/extra_ca /tmp/extra_ca.crt && chmod 644 /tmp/extra_ca.crt \
      && printf 'Acquire::https::CaInfo "/tmp/extra_ca.crt";\n' > /etc/apt/apt.conf.d/99extra-ca; fi \
    && apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev
COPY infrastructure/docker/pg-sans-root.c /src/
RUN gcc -O2 -Wall -Werror -shared -fPIC -o /src/pg-sans-root.so /src/pg-sans-root.c -ldl

FROM ${PYTHON_IMAGE}
# PostgreSQL 16 (licence PostgreSQL) depuis le dépôt officiel PGDG ; libunwind8 (MIT) requise par Qdrant ;
# Tesseract (Apache-2.0) : OCR du mode Server (ADR-0017), sans téléchargement à l'exécution ;
# util-linux (image de base) fournit setpriv.
RUN --mount=type=secret,id=extra_ca \
    if [ -s /run/secrets/extra_ca ]; then \
      cp /run/secrets/extra_ca /tmp/extra_ca.crt && chmod 644 /tmp/extra_ca.crt \
      && printf 'Acquire::https::CaInfo "/tmp/extra_ca.crt";\n' > /etc/apt/apt.conf.d/99extra-ca; fi \
    && apt-get update \
    && apt-get install -y --no-install-recommends postgresql-common ca-certificates \
    && /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh -y \
    && apt-get install -y --no-install-recommends postgresql-16 libunwind8 \
       tesseract-ocr tesseract-ocr-fra tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/* /etc/apt/apt.conf.d/99extra-ca /tmp/extra_ca.crt \
    && useradd --no-log-init --uid 10001 --home-dir /var/lib/urag --create-home urag
# Qdrant (Apache-2.0), même version qu'en mode Server ; binaire de l'image officielle (Debian bookworm).
COPY --from=qdrant /qdrant/qdrant /usr/local/bin/qdrant
COPY --from=build /opt/urag /opt/urag
COPY --from=web /src/apps/web/dist /opt/urag-resources/web
COPY database /opt/urag-resources/database
COPY --from=shim /src/pg-sans-root.so /opt/urag-resources/pg-sans-root.so
COPY infrastructure/docker/hosted-entrypoint.sh /usr/local/bin/urag-hosted
RUN mkdir -p /opt/urag-resources/pgsql /opt/urag-resources/qdrant \
    && ln -s /usr/lib/postgresql/16/bin /opt/urag-resources/pgsql/bin \
    && ln -s /usr/local/bin/qdrant /opt/urag-resources/qdrant/qdrant \
    && chmod 755 /usr/local/bin/urag-hosted
ENV PATH=/opt/urag/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    URAG_RESOURCES=/opt/urag-resources \
    URAG_DATA_DIR=/data \
    PORT=8080
EXPOSE 8080
# Démarre en root uniquement pour donner le dossier de données au compte urag, puis abandonne ces droits
# (PostgreSQL refuse de tourner en root).
CMD ["urag-hosted"]
