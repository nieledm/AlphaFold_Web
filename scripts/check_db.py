#!/usr/bin/env python3
"""
Verificacao rapida do banco MySQL/ORM (rode DENTRO do container):
    python scripts/check_db.py

Confere: conexao, tabelas criadas, contagem de linhas (ORM) e acesso ao model
por atributo E por chave (shim _RowCompat).
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from sqlalchemy import text, inspect, func  # noqa: E402
from db import engine, session_scope  # noqa: E402
from models import User, Upload, Log, Config  # noqa: E402


def main():
    print("== 1) Conexao ==")
    with engine.connect() as c:
        print("   SELECT 1 ->", c.execute(text("SELECT 1")).scalar())
        print("   VERSION  ->", c.execute(text("SELECT VERSION()")).scalar())

    print("== 2) Tabelas ==")
    tables = inspect(engine).get_table_names()
    print("   ", tables)
    for t in ("users", "uploads", "logs", "config"):
        if t not in tables:
            print(f"   [FALTA] tabela '{t}' nao existe — rode init_db().")

    print("== 3) Contagens (ORM) ==")
    with session_scope() as s:
        for model in (User, Upload, Log, Config):
            n = s.query(func.count()).select_from(model).scalar()
            print(f"   {model.__tablename__}: {n}")

        print("== 4) Acesso ao model por indice E por chave (shim) ==")
        u = s.query(User).first()
        if u:
            print("   u[0] =", u[0], "| u['email'] =", u['email'], "| u.email =", u.email)
        else:
            print("   (sem usuarios ainda — ok)")

    print("\nOK: banco MySQL + ORM funcionando.")


if __name__ == "__main__":
    main()
