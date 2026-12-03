#!/usr/bin/env bash
# Respaldo de la base de SICODE. Lo ejecuta cron cada dia; guarda los ultimos 14.
# Restaurar:  gunzip -c backups/sicode-FECHA.sql.gz | docker compose exec -T sicodedb psql -U sicode -d sicode
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p backups
umask 077
out="backups/sicode-$(date +%Y%m%d-%H%M).sql.gz"
docker compose exec -T sicodedb pg_dump -U sicode -d sicode --no-owner | gzip > "$out"
[ -s "$out" ] || { rm -f "$out"; echo "respaldo vacio"; exit 1; }
ls -1t backups/sicode-*.sql.gz | tail -n +15 | xargs -r rm -f
echo "$(date -Is) ok $out"
