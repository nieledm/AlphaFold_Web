"""Rotas de usuário (FastAPI) — equivalentes ao users_bp do Flask."""
from fastapi import APIRouter, Request, Depends
from fastapi.responses import JSONResponse

from db import session_scope
from models import Upload
from apps.slurm.validation import safe_component
from fastapi_app.core import render, require_login

router = APIRouter()


@router.get("/dashboard", name="users.dashboard")
async def dashboard(request: Request, _=Depends(require_login)):
    with session_scope() as s:
        uploads = (s.query(Upload)
                     .filter(Upload.user_id == request.session["user_id"])
                     .order_by(Upload.created_at.desc())
                     .all())
    return render(request, "dashboard.html", uploads=uploads, active_page="dashboard")


@router.get("/dashboard/job/{base_name}/log", name="users.job_log")
async def job_log(request: Request, base_name: str):
    if not request.session.get("user_id"):
        return JSONResponse({"error": "Não autenticado"}, status_code=401)
    try:
        base_name = safe_component(base_name, "base_name")
    except ValueError:
        return JSONResponse({"error": "Identificador inválido"}, status_code=400)

    with session_scope() as s:
        up = (s.query(Upload)
                .filter(Upload.base_name == base_name,
                        Upload.user_id == request.session["user_id"])
                .first())
        if not up:
            return JSONResponse({"error": "Job não encontrado"}, status_code=404)
        return JSONResponse({
            "base_name": base_name,
            "status": up.status,
            "error_log": up.error_log or "",
            "updated_at": up.updated_at,
        })


@router.get("/aviso/{aviso_id}", name="users.aviso")
async def aviso(request: Request, aviso_id: int):
    avisos = {
        1: "Um email de confimação foi enviado para o endereço de email cadastrado. "
           "Por favor, verifique a sua caixa de entrada (ou spam) para confirmar o seu e-mail.",
        2: "Seu e-mail foi confirmado! Agora é só aguardar a aprovação do administrador.",
        3: "A sua conta foi ativada com sucesso!",
    }
    return render(request, "base_avisos.html",
                  aviso_mensagem=avisos.get(aviso_id, "Aviso desconhecido."))


@router.get("/sobre", name="users.sobre")
async def sobre(request: Request):
    return render(request, "sobre.html", active_page="sobre")
