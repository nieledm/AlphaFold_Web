"""
Infra comum do app FastAPI (item E).

Objetivo: REAPROVEITAR os templates Jinja existentes (que usam url_for do Flask
e get_flashed_messages) sem reescrevê-los. Para isso injetamos, por requisição,
funções `url_for` e `get_flashed_messages` compatíveis com a API do Flask, além
de `session`/`nome_usuario`.

Sessão: Starlette SessionMiddleware (cookie assinado). Flash: lista em sessão.
Autorização: dependencies (require_login / require_admin) que redirecionam.
"""
import os
from datetime import datetime

from fastapi import Request
from fastapi.responses import RedirectResponse
from starlette.templating import Jinja2Templates

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

_templates = Jinja2Templates(directory=TEMPLATES_DIR)


def _format_datetime(value, format="%Y-%m-%d %H:%M"):
    """Mesmo filtro do Flask (app.py), tolerante a ISO e a 'YYYY-mm-dd HH:MM:SS'."""
    if value is None or value == "":
        return ""
    if isinstance(value, str):
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
            try:
                value = datetime.strptime(value, fmt)
                break
            except ValueError:
                continue
        else:
            return value  # formato desconhecido: devolve como veio
    return value.strftime(format)


_templates.env.filters["format_datetime"] = _format_datetime


# --------------------------------------------------------------------------
# Flash (compatível com o Flask: categorias + get_flashed_messages)
# --------------------------------------------------------------------------
def flash(request: Request, message: str, category: str = "message"):
    request.session.setdefault("_flashes", []).append((category, message))


def _make_get_flashed_messages(request: Request):
    def get_flashed_messages(with_categories=False, category_filter=()):
        flashes = list(request.session.get("_flashes", []))
        request.session["_flashes"] = []
        if category_filter:
            flashes = [f for f in flashes if f[0] in category_filter]
        if with_categories:
            return flashes
        return [m for _, m in flashes]
    return get_flashed_messages


def _make_url_for(request: Request):
    def url_for(name, **params):
        # Estáticos: o template usa url_for('static', filename='css/x.css')
        if name == "static":
            filename = params.get("filename") or params.get("path") or ""
            return "/static/" + str(filename).lstrip("/")
        params.pop("_external", None)  # Flask-ism; url_for do Starlette já é absoluto
        try:
            return str(request.url_for(name, **params))
        except Exception:
            return "#"
    return url_for


def render(request: Request, template_name: str, **context):
    """TemplateResponse com os globals compatíveis com Flask já injetados."""
    ctx = {
        "request": request,
        "url_for": _make_url_for(request),
        "get_flashed_messages": _make_get_flashed_messages(request),
        "session": request.session,
        "nome_usuario": request.session.get("user_name", "Usuário"),
    }
    ctx.update(context)
    # Starlette >=0.29 / 1.x: assinatura (request, name, context)
    return _templates.TemplateResponse(request, template_name, ctx)


# --------------------------------------------------------------------------
# Autorização (dependencies)
# --------------------------------------------------------------------------
class _RedirectException(Exception):
    def __init__(self, location: str):
        self.location = location


def require_login(request: Request):
    """Garante login; senão redireciona para /login."""
    if not request.session.get("user_id"):
        flash(request, "Você precisa estar logado para acessar esta página.", "warning")
        raise _RedirectException("/login")
    return request.session


def require_admin(request: Request):
    """Garante admin; senão redireciona (login ou dashboard)."""
    if not request.session.get("user_id"):
        flash(request, "Você precisa estar logado para acessar esta página.", "warning")
        raise _RedirectException("/login")
    if not request.session.get("is_admin"):
        flash(request, "Acesso não autorizado.", "danger")
        raise _RedirectException("/dashboard")
    return request.session


def install_exception_handlers(app):
    @app.exception_handler(_RedirectException)
    async def _redirect_handler(request: Request, exc: _RedirectException):
        return RedirectResponse(exc.location, status_code=303)
