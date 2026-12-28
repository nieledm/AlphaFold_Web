"""
Modelos ORM (SQLAlchemy puro) — item B.

Reflete o schema REAL usado pelo codigo (inclui colunas que faltavam no
CREATE TABLE do SQLite, como uploads.error_log). is_active e is_admin sao
INTEGER (is_active e tri-estado: 0=pendente, 1=ativo, 2=inativado).
"""
from sqlalchemy import Column, Integer, String, Text, ForeignKey

from db import Base


class _RowCompat:
    """Shim TRANSICIONAL: deixa uma instancia do model ser usada como o antigo
    sqlite3.Row/_Row da ponte, ou seja acesso por ATRIBUTO (obj.email) E por
    CHAVE (obj['email']). Permite migrar as *chamadas* de SQL para ORM sem ter
    que reescrever, de uma vez, todos os consumidores que fazem row['coluna'].
    Pode ser removido quando os consumidores usarem so atributos.
    """

    def __getitem__(self, key):
        if isinstance(key, int):
            return getattr(self, self.__table__.columns.keys()[key])
        return getattr(self, key)

    def get(self, key, default=None):
        return getattr(self, key, default)

    def keys(self):
        return list(self.__table__.columns.keys())

    def __iter__(self):
        return (getattr(self, c) for c in self.__table__.columns.keys())


class User(_RowCompat, Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(150), nullable=False)
    email = Column(String(190), unique=True, nullable=False)  # 190 p/ indice utf8mb4
    password = Column(String(255), nullable=False)
    is_admin = Column(Integer, default=0)
    is_active = Column(Integer, default=0)  # 0=pendente, 1=ativo, 2=inativado

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "is_admin": self.is_admin,
            "is_active": self.is_active,
        }


class Upload(_RowCompat, Base):
    __tablename__ = "uploads"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    file_name = Column(String(255), nullable=False)
    base_name = Column(String(255), nullable=False, index=True)
    status = Column(String(50), nullable=False, default="PENDENTE")
    # created_at/updated_at ficam como texto (ISO) para espelhar os dados atuais;
    # podem virar DateTime quando o ultimo modulo raw-SQL for migrado.
    created_at = Column(String(40))
    updated_at = Column(String(40))
    priority = Column(Integer, default=0)
    job_id = Column(String(20))
    details = Column(Text)
    error_log = Column(Text)  # FALTAVA no schema SQLite; essencial p/ o item C

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "file_name": self.file_name,
            "base_name": self.base_name,
            "status": self.status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "priority": self.priority,
            "job_id": self.job_id,
            "details": self.details,
            "error_log": self.error_log,
        }


class Log(_RowCompat, Base):
    __tablename__ = "logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True)
    action = Column(String(255), nullable=False)
    timestamp = Column(String(40), nullable=False)
    details = Column(Text)


class Config(_RowCompat, Base):
    __tablename__ = "config"

    key = Column(String(100), primary_key=True)
    value = Column(Text)
