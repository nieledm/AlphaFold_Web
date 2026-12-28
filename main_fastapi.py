"""
Entrada do app FastAPI (item E) — migração incremental do Flask.

Rodar (dev):  uvicorn main_fastapi:app --host 0.0.0.0 --port 5056

Reaproveita a camada ORM/negócio (db.py, models.py, apps/slurm/*, conections.py,
settings_store) e os TEMPLATES Jinja do Flask (via shims em fastapi_app/core.py).
Routers portados: auth, users. Próximos: admin, logs, monitor, alphafold, config,
e o canal de tempo real (socket.io ASGI).
"""
import os

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from database import init_db
from fastapi_app.core import install_exception_handlers
from fastapi_app.routers import auth, users, admin, logs, config

SECRET_KEY = os.getenv("SECRET_KEY", "dev-insecure-change-me")

app = FastAPI(title="AlphaFold Web (FastAPI)")

# Sessão em cookie assinado (equivalente à session do Flask).
app.add_middleware(SessionMiddleware, secret_key=SECRET_KEY, session_cookie="afweb_session")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")

install_exception_handlers(app)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(admin.router)
app.include_router(logs.router)
app.include_router(config.router)


@app.on_event("startup")
def _startup():
    try:
        init_db()
        print("[startup] init_db OK")
    except Exception as e:
        print(f"[startup] init_db falhou: {e}")
