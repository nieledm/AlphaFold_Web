"""
Camada de banco (SQLAlchemy) — item B (migracao SQLite -> MySQL).

Engine + Session para a aplicacao. Usa SQLAlchemy "puro" (sem Flask-SQLAlchemy)
para ser portavel tambem ao futuro FastAPI (item E). scoped_session garante
uma sessao por thread (o monitor roda em threads de background).
"""
import os
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker, scoped_session, declarative_base

# db.py e NEUTRO de framework (nao importa config.py / Flask / eventlet): le a
# config do banco direto do ambiente. Assim serve tanto o Flask quanto o FastAPI.
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    # .env pode nao existir / nao ser legivel; as vars vem do env_file do compose.
    pass

MYSQL_HOST = os.getenv("MYSQL_HOST", "mysql")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "alphafold")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
MYSQL_DB = os.getenv("MYSQL_DB", "alphafold_web")

DATABASE_URL = URL.create(
    "mysql+pymysql",
    username=MYSQL_USER,
    password=MYSQL_PASSWORD,
    host=MYSQL_HOST,
    port=MYSQL_PORT,
    database=MYSQL_DB,
    query={"charset": "utf8mb4"},
)

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,   # evita "MySQL server has gone away"
    pool_recycle=280,     # recicla conexoes antes do wait_timeout do MySQL
    future=True,
)

SessionLocal = scoped_session(
    sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)
)

Base = declarative_base()


@contextmanager
def session_scope():
    """Fornece uma sessao transacional: commit no sucesso, rollback no erro."""
    s = SessionLocal()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()
