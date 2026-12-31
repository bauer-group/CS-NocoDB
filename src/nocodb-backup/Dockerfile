# =============================================================================
#  CS-NocoDB · NocoDB-Backup — meta image on the central BackupHelper engine
# -----------------------------------------------------------------------------
#  Thin wrapper: FROM the central BackupHelper engine + the NocoDB extension
#  plugin. The generic backup logic (pg_dump custom format, deterministic tar of the
#  NocoDB data volume, retention, sha256 manifest, off-site S3, alerting, the
#  restore CLI, off-site DR hydration) lives in the engine, which ships the
#  postgres 18 client, a non-root user, tini and a functional healthcheck.
#
#  The NocoDB-specific parts are the `nocodb_backup_ext` plugin (see ./plugin):
#    * `nocodb-rest` Source  — REST-API export (bases/tables/schema/records/
#                              attachments) as one snapshot component.
#    * `nocodb` command group — restore-schema / restore-records /
#                              restore-attachments / healthcheck, mounted under
#                              the engine CLI.
#    * `post_restore` hook    — empties the NocoDB instances' Redis cache after a
#                              database restore (cluster stacks, NOCODB_REDIS_URL).
#  The engine discovers all three via entry points at runtime. The raw DB dump and
#  data-file restores are inherited generically:
#    backuphelper restore <id> --only database    (pg_dump restore)
#    backuphelper restore <id> --only nocodb-data (data-file extract)
#
#  See docs/migration.md in the BackupHelper repo.
# =============================================================================
ARG BACKUPHELPER_VERSION=latest

# -------------------------------------------------------------------------------
# Stage 1: Test — plugin tests gate the image build (composable test gate)
# -------------------------------------------------------------------------------
FROM ghcr.io/bauer-group/cs-backuphelper/backuphelper:${BACKUPHELPER_VERSION} AS test

USER root
COPY plugin /opt/nocodb-plugin
# httpx comes from the plugin's own dependencies; backuphelper is already present
# in the engine image (it is deliberately NOT a plugin dependency).
RUN pip install --no-cache-dir /opt/nocodb-plugin pytest \
    && python -m pytest /opt/nocodb-plugin/tests -q

# -------------------------------------------------------------------------------
# Stage 2: Production — engine + plugin only
# -------------------------------------------------------------------------------
FROM ghcr.io/bauer-group/cs-backuphelper/backuphelper:${BACKUPHELPER_VERSION} AS prod

USER root
COPY plugin /opt/nocodb-plugin
RUN pip install --no-cache-dir /opt/nocodb-plugin \
    && rm -rf /opt/nocodb-plugin/tests

# Fail the build unless the test stage passed (creates a dependency on it).
COPY --from=test /opt/nocodb-plugin/pyproject.toml /tmp/plugin-tests-passed
RUN rm -f /tmp/plugin-tests-passed

# ── OCI / BAUER GROUP labels ───────────────────────────────────────────────
LABEL vendor="BAUER GROUP"
LABEL maintainer="Karl Bauer <karl.bauer@bauer-group.com>"
LABEL org.opencontainers.image.title="NocoDB Backup"
LABEL org.opencontainers.image.licenses="MIT"
LABEL org.opencontainers.image.vendor="BAUER GROUP"
LABEL org.opencontainers.image.authors="Karl Bauer <karl.bauer@bauer-group.com>"
LABEL org.opencontainers.image.source="https://github.com/bauer-group/CS-NocoDB"
LABEL org.opencontainers.image.url="https://github.com/bauer-group/CS-NocoDB"
LABEL org.opencontainers.image.documentation="https://github.com/bauer-group/CS-NocoDB#readme"
LABEL org.opencontainers.image.description="NocoDB backup (PostgreSQL + data files + REST-API export) via the central BackupHelper engine - BAUER GROUP Edition"
LABEL com.bauer-group.image.component="backup"
LABEL com.bauer-group.image.stack="nocodb"
LABEL org.opencontainers.image.version="1.0.33"

# The engine's healthcheck (same timing), plus unhealthy when no backup is
# configured: the engine alone reports a daemon without jobs as healthy for 26 h
# after every start, and a run without any active source as a success.
HEALTHCHECK --interval=60s --timeout=10s --start-period=20s --retries=3 \
    CMD backuphelper nocodb healthcheck || exit 1

# Drop back to the engine's non-root user; inherit ENTRYPOINT.
# The compose files override it with user: "0:0" - nocodb-server writes its
# data volume as root, and a restore of that volume has to write there too.
USER backup

# Sources / destinations / schedule come from BACKUP_CONFIG_JSON in compose.
# Restore: `docker compose run --rm nocodb-backup nocodb restore-schema <id>` etc.
