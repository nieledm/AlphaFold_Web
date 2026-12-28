"""
Camada de acesso a dados.

MIGRACAO EM ANDAMENTO (item B): o backend agora e MySQL via SQLAlchemy (db.py).
Enquanto os 15 modulos sao convertidos para o ORM, `get_db_connection()` e uma
PONTE TEMPORARIA que oferece a mesma interface do sqlite3 (conn.execute, cursor,
context manager, Row com acesso por indice E por chave, placeholder "?") porem
rodando sobre o engine MySQL. Assim o app funciona em MySQL imediatamente e os
modulos migram um a um. Quando todos usarem SessionLocal/ORM, esta ponte sai.
"""
from db import engine, Base, SessionLocal
import models  # registra os modelos em Base.metadata


# ---------------------------------------------------------------------------
# Row estilo sqlite3 (acesso por indice E por chave)
# ---------------------------------------------------------------------------
class _Row:
    __slots__ = ("_keys", "_vals", "_map")

    def __init__(self, keys, vals):
        self._keys = keys
        self._vals = tuple(vals)
        self._map = dict(zip(keys, self._vals))

    def __getitem__(self, k):
        return self._vals[k] if isinstance(k, int) else self._map[k]

    def get(self, k, default=None):
        return self._map.get(k, default)

    def keys(self):
        return list(self._keys)

    def __iter__(self):
        return iter(self._vals)

    def __len__(self):
        return len(self._vals)

    def __repr__(self):
        return "<Row %r>" % (self._map,)


class _Cursor:
    def __init__(self, raw_cursor):
        self._cur = raw_cursor

    def execute(self, sql, params=None):
        # sqlite usa "?"; PyMySQL usa "%s". Nenhuma query do app tem "%" literal
        # no texto SQL (os "%" de LIKE estao nos VALORES dos parametros).
        if params:
            self._cur.execute(sql.replace("?", "%s"), tuple(params))
        else:
            self._cur.execute(sql)
        return self

    def _keys(self):
        return [d[0] for d in self._cur.description] if self._cur.description else []

    def fetchone(self):
        row = self._cur.fetchone()
        return None if row is None else _Row(self._keys(), row)

    def fetchall(self):
        keys = self._keys()
        return [_Row(keys, r) for r in self._cur.fetchall()]

    @property
    def lastrowid(self):
        return self._cur.lastrowid

    @property
    def rowcount(self):
        return self._cur.rowcount

    def close(self):
        self._cur.close()


class _Conn:
    def __init__(self, raw):
        self._raw = raw

    def execute(self, sql, params=None):
        cur = _Cursor(self._raw.cursor())
        return cur.execute(sql, params)

    def cursor(self):
        return _Cursor(self._raw.cursor())

    def commit(self):
        self._raw.commit()

    def rollback(self):
        self._raw.rollback()

    def close(self):
        self._raw.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        # Semantica do "with sqlite3": commit no sucesso, rollback no erro.
        if exc_type is None:
            self._raw.commit()
        else:
            self._raw.rollback()
        self._raw.close()
        return False


def get_db_connection():
    """[TRANSICIONAL] Conexao estilo sqlite3 sobre o engine MySQL (ver docstring do modulo)."""
    return _Conn(engine.raw_connection())


# ---------------------------------------------------------------------------
# Inicializacao / schema
# ---------------------------------------------------------------------------
def init_db():
    """Cria as tabelas (se nao existirem) e um admin padrao se nao houver usuarios."""
    Base.metadata.create_all(bind=engine)

    from werkzeug.security import generate_password_hash
    from models import User

    s = SessionLocal()
    try:
        if s.query(User).count() == 0:
            print("Banco vazio detectado. Criando usuario Admin padrao...")
            admin_email = "admin@aplhafold3"
            admin_pass = "@Dmin514"
            admin = User(
                name="admin",
                email=admin_email,
                # werkzeug (compativel com o check_password_hash usado no login)
                password=generate_password_hash(admin_pass),
                is_admin=1,
                is_active=1,
            )
            s.add(admin)
            s.commit()
            print(f"admin criado: {admin_email} / {admin_pass}")
    finally:
        s.close()


def get_user_by_email(email):
    """Busca um usuario pelo e-mail (retorna Row com acesso por chave)."""
    conn = get_db_connection()
    try:
        return conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    finally:
        conn.close()


if __name__ == "__main__":
    print("Inicializando o banco (MySQL)...")
    init_db()
    print("Banco pronto.")
