"""
Camada de acesso a dados.

Item B concluido: o backend e MySQL via SQLAlchemy (db.py) e todos os modulos
usam o ORM (SessionLocal/models). A antiga "ponte" estilo sqlite3
(get_db_connection) foi removida. Este modulo expoe apenas:
  - init_db(): cria o schema e um admin padrao se o banco estiver vazio;
  - get_user_by_email(email): busca ORM usada pela autenticacao.
"""
from db import engine, Base, SessionLocal
import models  # registra os modelos em Base.metadata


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
    """Busca um usuario pelo e-mail (ORM). Retorna um User (acesso por atributo
    E por chave, via _RowCompat) ou None."""
    from models import User
    s = SessionLocal()
    try:
        return s.query(User).filter(User.email == email).first()
    finally:
        s.close()


if __name__ == "__main__":
    print("Inicializando o banco (MySQL)...")
    init_db()
    print("Banco pronto.")
