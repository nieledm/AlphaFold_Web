#!/usr/bin/env python3
"""
Migra os dados do SQLite (database.db) para o MySQL configurado no .env.

Uso (dentro do container ou com o .env carregado):
    python scripts/migrate_sqlite_to_mysql.py

Idempotencia: usa INSERT ... ON DUPLICATE KEY UPDATE, entao pode rodar de novo
sem duplicar. Cria o schema (create_all) antes de copiar.
"""
import os
import sys
import sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from db import engine, Base  # noqa: E402
import models  # noqa: E402  (registra os modelos)

SQLITE_PATH = os.path.join(ROOT, "database.db")

# Colunas de destino por tabela (so copiamos as que existirem na origem).
TABLES = {
    "users": ["id", "name", "email", "password", "is_admin", "is_active"],
    "uploads": ["id", "user_id", "file_name", "base_name", "status",
                "created_at", "updated_at", "priority", "job_id", "details", "error_log"],
    "logs": ["id", "user_id", "action", "timestamp", "details"],
    "config": ["key", "value"],
}


def main():
    if not os.path.exists(SQLITE_PATH):
        print(f"[AVISO] SQLite nao encontrado em {SQLITE_PATH} — nada a migrar.")
        return

    print("Criando schema no MySQL (se necessario)...")
    Base.metadata.create_all(bind=engine)

    src = sqlite3.connect(SQLITE_PATH)
    src.row_factory = sqlite3.Row
    raw = engine.raw_connection()
    try:
        cur = raw.cursor()
        for table, cols in TABLES.items():
            try:
                rows = src.execute(f"SELECT * FROM {table}").fetchall()
            except sqlite3.OperationalError as e:
                print(f"[AVISO] Tabela {table} inexistente na origem: {e}")
                continue
            if not rows:
                print(f"{table}: 0 linhas")
                continue

            present = set(rows[0].keys())
            usecols = [c for c in cols if c in present]
            col_sql = ", ".join(f"`{c}`" for c in usecols)
            ph = ", ".join(["%s"] * len(usecols))
            upd = ", ".join(f"`{c}`=VALUES(`{c}`)" for c in usecols if c != "id")
            sql = f"INSERT INTO `{table}` ({col_sql}) VALUES ({ph})"
            if upd:
                sql += f" ON DUPLICATE KEY UPDATE {upd}"

            for r in rows:
                cur.execute(sql, tuple(r[c] for c in usecols))
            print(f"{table}: {len(rows)} linhas migradas ({', '.join(usecols)})")

        raw.commit()
        print("Migracao concluida.")
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()
        src.close()


if __name__ == "__main__":
    main()
