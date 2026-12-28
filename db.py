"""
Camada de banco (SQLAlchemy) — item B (migracao SQLite -> MySQL).

Engine + Session para a aplicacao. Usa SQLAlchemy "puro" (sem Flask-SQLAlchemy)
para ser portavel tambem ao futuro FastAPI (item E). scoped_session garante
uma sessao por thread (o monitor roda em threads de background).
"""
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker, scoped_session, declarative_base

from config import MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DB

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
