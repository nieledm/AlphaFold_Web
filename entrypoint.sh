#!/usr/bin/env bash
# =====================================================================
# entrypoint do container AlphaFold_Web
#  1) espera o MySQL aceitar conexao (evita corrida no startup)
#  2) cria o schema (idempotente: create_all)
#  3) sobe o gunicorn
# =====================================================================
set -e

echo "[entrypoint] Aguardando o MySQL..."
python - <<'PY'
import sys, time
from sqlalchemy import text
from db import engine
for i in range(30):
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
        print("[entrypoint] MySQL pronto.")
        break
    except Exception as e:
        print("[entrypoint] ...aguardando (%d/30): %s" % (i + 1, e.__class__.__name__))
        time.sleep(2)
else:
    print("[entrypoint] MySQL nao respondeu a tempo. Verifique MYSQL_HOST/porta/rede.")
    sys.exit(1)
PY

echo "[entrypoint] Garantindo o schema (create_all)..."
python -c "from database import init_db; init_db()"

echo "[entrypoint] Subindo o gunicorn..."
exec gunicorn --worker-class eventlet -w 1 -b 0.0.0.0:5055 app:app
