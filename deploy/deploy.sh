#!/usr/bin/env bash
#
# Despliega SICODE al VPS (https://sicodec.arno.services).
#
#   bash deploy/deploy.sh                       # sube, construye y reinicia
#   bash deploy/deploy.sh db [ruta/dbSICODE.db] # copia los datos de SQLite a PostgreSQL (solo si esta vacio)
#   bash deploy/deploy.sh datos                 # sube plantillas, firmas, repositorio y datos de ODI
#   bash deploy/deploy.sh check                 # solo revisa el estado, no cambia nada
#
# Solo toca /root/sicode y los contenedores sicode_*. No toca ArnoAPI, ArnoAI ni los demas.
# Las claves se generan UNA vez en el servidor (/root/sicode/.env) y el deploy nunca las pisa.

set -euo pipefail

# El acceso SSH no va en el repositorio: variable DEPLOY_SERVER o archivo deploy/.servidor (ignorado por git).
SERVER="${DEPLOY_SERVER:-$(cat "$(dirname "${BASH_SOURCE[0]}")/.servidor" 2>/dev/null || true)}"
[ -n "$SERVER" ] || { echo "ERROR: define DEPLOY_SERVER (usuario@servidor) o crea deploy/.servidor" >&2; exit 1; }
REMOTE_DIR="${DEPLOY_REMOTE_DIR:-/root/sicode}"
HOST="${DEPLOY_HOST:-sicodec.arno.services}"
LOCAL_DB="${SICODE_DB:-/d/SICODE/DB/dbSICODE.db}"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

say()  { printf '==> %s\n' "$*"; }
fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
ssh_run() { ssh -o BatchMode=yes -o ConnectTimeout=15 "$SERVER" "$@"; }

check() {
  say "Estado en $SERVER"
  ssh_run "cd '$REMOTE_DIR' 2>/dev/null && docker compose ps --format 'table {{.Name}}\t{{.Status}}' || echo 'SICODE aun no esta desplegado'"
  say "Salud publica"
  curl -fsS -o /dev/null -w 'HTTP %{http_code}\n' --max-time 15 "https://$HOST/login" || echo "(sin respuesta aun)"
}

migrar_db() {
  local origen="${1:-$LOCAL_DB}"
  [ -f "$origen" ] || fail "No encuentro la base: $origen"
  local snap; snap="$(mktemp)"
  # copia consistente aunque SICODE este abierto (modo WAL)
  python -c "import sqlite3,sys; s=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close(); s.close()" "$origen" "$snap" \
    || fail "No pude copiar la base local."
  say "Subiendo base ($(du -h "$snap" | cut -f1))..."
  ssh_run "cat > /tmp/dbSICODE.db" < "$snap"
  rm -f "$snap"
  say "Importando a PostgreSQL..."
  ssh_run "cd '$REMOTE_DIR' && docker cp /tmp/dbSICODE.db sicode_app:/tmp/dbSICODE.db && docker compose exec -T -u root app chmod 644 /tmp/dbSICODE.db && docker compose exec -T app python -m deploy.migrar_sqlite_a_postgres /tmp/dbSICODE.db; rc=\$?; rm -f /tmp/dbSICODE.db; docker compose exec -T -u root app rm -f /tmp/dbSICODE.db; exit \$rc"
}

datos_extra() {
  local base="${SICODE_DATOS:-/d/SICODE}"
  [ -d "$base/MODULOS" ] || fail "No encuentro $base/MODULOS"
  say "Subiendo plantillas, firmas, repositorio y datos de ODI..."
  ( cd "$base" && tar czf - MODULOS/AUTODOC MODULOS/RIBOT/PLANTILLAS MODULOS/SIGNA/FIRMAS MODULOS/REPOSITORIO MODULOS/ODI/odi_data.json MODULOS/ODI/ARCHIVOS ) \
    | ssh_run "docker exec -i -u root sicode_app sh -c 'tar xzf - -C /data && chown -R sicode /data'"
  say "Listo."
}

[ "${1:-}" = "datos" ] && { datos_extra; exit 0; }
[ "${1:-}" = "check" ] && { check; exit 0; }
[ "${1:-}" = "db" ] && { migrar_db "${2:-}"; exit 0; }

for p in app/main.py Dockerfile .dockerignore deploy/requirements-server.txt deploy/docker-compose.prod.yml deploy/backup.sh deploy/migrar_sqlite_a_postgres.py; do
  [ -e "$p" ] || fail "Falta '$p'. Ejecuta el deploy desde la carpeta completa del proyecto."
done
ssh_run "true" || fail "No pude entrar a $SERVER. Revisa tu clave SSH."

say "Subiendo codigo..."
tar czf - --exclude='__pycache__' --exclude='*.pyc' --exclude='app/db' --exclude='app/data' \
    app Dockerfile .dockerignore deploy \
  | ssh_run "mkdir -p '$REMOTE_DIR' && rm -rf '$REMOTE_DIR/.incoming' && mkdir -p '$REMOTE_DIR/.incoming' \
      && tar xzf - -C '$REMOTE_DIR/.incoming' \
      && rm -rf '$REMOTE_DIR/src' && mkdir '$REMOTE_DIR/src' \
      && mv '$REMOTE_DIR/.incoming/app' '$REMOTE_DIR/.incoming/Dockerfile' '$REMOTE_DIR/.incoming/.dockerignore' '$REMOTE_DIR/src/' \
      && mkdir '$REMOTE_DIR/src/deploy' && mv '$REMOTE_DIR/.incoming/deploy/requirements-server.txt' '$REMOTE_DIR/.incoming/deploy/migrar_sqlite_a_postgres.py' '$REMOTE_DIR/src/deploy/' \
      && mv -f '$REMOTE_DIR/.incoming/deploy/docker-compose.prod.yml' '$REMOTE_DIR/docker-compose.yml' \
      && mv -f '$REMOTE_DIR/.incoming/deploy/backup.sh' '$REMOTE_DIR/backup.sh' && chmod 700 '$REMOTE_DIR/backup.sh' \
      && rm -rf '$REMOTE_DIR/.incoming'"

say "Preparando claves (solo la primera vez)..."
ssh_run "cd '$REMOTE_DIR' && if [ ! -f .env ]; then
  umask 077
  {
    echo \"PUBLIC_HOST=$HOST\"
    echo \"POSTGRES_PASSWORD=\$(openssl rand -hex 24)\"
    echo \"SICODE_SECRET=\$(openssl rand -hex 32)\"
  } > .env
  echo '  .env creado (claves nuevas, solo en el servidor)'
else
  echo '  .env ya existe: no se toca'
fi"

say "Construyendo imagen (la primera vez tarda varios minutos)..."
ssh_run "cd '$REMOTE_DIR/src' && docker build -q -t sicode-app:latest ."

say "Arrancando..."
ssh_run "cd '$REMOTE_DIR' && docker compose up -d --remove-orphans"

say "Esperando a que este sano..."
state=""
for i in $(seq 1 30); do
  state="$(ssh_run "docker inspect -f '{{.State.Health.Status}}' sicode_app 2>/dev/null" || true)"
  [ "$state" = "healthy" ] && break
  sleep 3
done
echo "  estado: $state"
[ "$state" = "healthy" ] || { ssh_run "docker logs --tail 40 sicode_app 2>&1"; fail "SICODE no quedo sano."; }

say "Respaldo diario..."
ssh_run "grep -q sicode/backup.sh /etc/cron.d/sicode-backup 2>/dev/null || echo '45 3 * * * root $REMOTE_DIR/backup.sh >> $REMOTE_DIR/backups/backup.log 2>&1' > /etc/cron.d/sicode-backup; mkdir -p '$REMOTE_DIR/backups'"

say "Verificando desde internet (el primer certificado HTTPS puede tardar un minuto)..."
ok=0
for i in $(seq 1 20); do
  if curl -fsS --max-time 10 -o /dev/null "https://$HOST/login" 2>/dev/null; then ok=1; break; fi
  sleep 5
done
[ "$ok" = 1 ] || fail "https://$HOST no respondio. Revisa DNS/certificado con: bash deploy/deploy.sh check"
echo "  OK  https://$HOST"
say "Listo. Si es la primera vez, copia los datos con: bash deploy/deploy.sh db"
