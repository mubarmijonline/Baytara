#!/usr/bin/env bash
# Give the live database a new password and publish its port on this machine only.
#
# Run as root, when half a minute of downtime is acceptable.
# The old container is kept, stopped, as the way back:
#   docker rm -f baytara-pg && docker rename baytara-pg-old baytara-pg && docker start baytara-pg
# (the new password stays valid there: it lives in the data, which both containers share).
set -euo pipefail
ENV_FILE=/development/projects/baytara/backend/.env
VOLUME=$(docker inspect baytara-pg --format '{{(index .Mounts 0).Name}}')
[ -n "$VOLUME" ] || { echo "no data volume found, nothing changed"; exit 1; }
count() { docker exec baytara-pg psql -U baytara -Atc "select (select count(*) from users), (select count(*) from payments), (select count(*) from enrollments)"; }

systemctl start baytara-backup.service   # waits for the dump; a failure stops here
cp -a "$ENV_FILE" /root/baytara-env.before-secure-db
before=$(count)

python3 - "$ENV_FILE" <<'PY'
import re, secrets, subprocess, sys
path, new = sys.argv[1], secrets.token_hex(24)
old = open(path).read()
changed = re.sub(r'^(DATABASE_URL=["\']?\w+(?:\+\w+)?://baytara:)[^@]+(@)',
                 lambda m: m.group(1) + new + m.group(2), old, flags=re.M)
assert changed != old, "DATABASE_URL not found"
# Through stdin, so the password is never in a process list. Written in place: owner and mode stay.
subprocess.run(["docker", "exec", "-i", "baytara-pg", "psql", "-U", "baytara", "-q", "-v", "ON_ERROR_STOP=1"],
               input=f"ALTER ROLE baytara PASSWORD '{new}';", text=True, check=True)
with open(path, "r+") as f:
    f.write(changed)
    f.truncate()
PY

docker stop -t 30 baytara-pg >/dev/null
docker rename baytara-pg baytara-pg-old
docker update --restart=no baytara-pg-old >/dev/null
docker run -d --name baytara-pg --restart unless-stopped -p 127.0.0.1:5433:5432 \
  -v "$VOLUME":/var/lib/postgresql/data -e POSTGRES_USER=baytara -e POSTGRES_DB=baytara \
  --log-opt max-size=20m --log-opt max-file=5 postgres:16 -c log_connections=on >/dev/null
for _ in $(seq 60); do docker exec baytara-pg pg_isready -U baytara -q && break; sleep 1; done
systemctl restart baytara-backend
echo "rows before: $before | after: $(count)"
