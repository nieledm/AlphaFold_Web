"""Rotas de administração de usuários (FastAPI) — equivalentes ao admins_bp."""
import os
import shutil

from fastapi import APIRouter, Request, Depends
from fastapi.responses import RedirectResponse
from sqlalchemy import or_

from db import session_scope
from models import User, Upload, Log
from apps.logs.utils import log_action
from apps.configuration.settings_store import get_setting
from fastapi_app.core import render, flash, require_admin
from fastapi_app import services

router = APIRouter()


def _redirect(location):
    return RedirectResponse(location, status_code=303)


def _list_users(request, is_active, template, titulo, active_page, ctx_key):
    search_query = request.query_params.get("search", "")
    with session_scope() as s:
        like = f"%{search_query}%"
        usuarios = (s.query(User)
                    .filter(User.is_active == is_active,
                            or_(User.name.like(like), User.email.like(like)))
                    .order_by(User.name.asc()).all())
    return render(request, template, titulo=titulo, active_page=active_page,
                  search_query=search_query, **{ctx_key: usuarios})


@router.get("/admin/usuarios_ativos", name="admins.usuarios_ativos")
async def usuarios_ativos(request: Request, _=Depends(require_admin)):
    return _list_users(request, 1, "usuarios_ativos.html", "Usuários Ativos",
                       "ativos", "usuarios_ativos")


@router.get("/admin/usuarios_pendentes", name="admins.usuarios_pendentes")
async def usuarios_pendentes(request: Request, _=Depends(require_admin)):
    return _list_users(request, 0, "usuarios_pendentes.html", "Usuários Pendentes de Ativação",
                       "pendentes", "usuarios_pendentes")


@router.get("/admin/usuarios_desativados", name="admins.usuarios_desativados")
async def usuarios_desativados(request: Request, _=Depends(require_admin)):
    return _list_users(request, 2, "usuarios_desativados.html", "Usuários Desativados",
                       "desativados", "usuarios_desativados")


@router.post("/admin/aprovar/{user_id}", name="admins.aprovar_usuario")
async def aprovar_usuario(request: Request, user_id: int, _=Depends(require_admin)):
    admin_user_id = request.session.get("user_id")
    try:
        nome = email = None
        with session_scope() as s:
            user = s.query(User).filter(User.id == user_id).first()
            if user:
                if user.is_active == 1:
                    flash(request, f"Usuário {user.name} já está ativo.", "info")
                    log_action(admin_user_id, "Tentativa de aprovação de usuário já ativo",
                               f"ID: {user_id}, Nome: {user.name}, Email: {user.email}")
                    return _redirect("/admin/usuarios_ativos")
                user.is_active = 1
                nome, email = user.name, user.email
            else:
                flash(request, "Usuário não encontrado!", "error")
                log_action(admin_user_id, "Tentativa de aprovação de usuário inexistente",
                           f"ID do usuário tentado: {user_id}")
        if nome is not None:
            services.send_activation_email(email, nome)
            flash(request, f"Usuário {nome} ativado com sucesso!", "success")
            log_action(admin_user_id, "Usuário Aprovado",
                       f"ID: {user_id}, Nome: {nome}, Email: {email}")
    except Exception as e:
        flash(request, f"Ocorreu um erro ao aprovar o usuário: {e}", "danger")
        log_action(admin_user_id, "Erro ao aprovar usuário", f"ID do usuário: {user_id}. Erro: {e}")
    return _redirect("/admin/usuarios_ativos")


@router.post("/admin/inativar/{user_id}", name="admins.inativar_usuario")
async def inativar_usuario(request: Request, user_id: int, _=Depends(require_admin)):
    admin_user_id = request.session.get("user_id")
    try:
        with session_scope() as s:
            user = s.query(User).filter(User.id == user_id).first()
            if user:
                if user.is_active == 2:
                    flash(request, f"Usuário {user.name} já está inativado.", "info")
                    log_action(admin_user_id, "Tentativa de inativar usuário já inativado",
                               f"ID: {user_id}, Nome: {user.name}, Email: {user.email}")
                    return _redirect("/admin/usuarios_desativados")
                user.is_active = 2
                flash(request, f"Usuário {user.name} desativado com sucesso!", "warning")
                log_action(admin_user_id, "Usuário Desativado",
                           f"ID: {user_id}, Nome: {user.name}, Email: {user.email}")
            else:
                flash(request, "Usuário não encontrado!", "error")
                log_action(admin_user_id, "Tentativa de inativação de usuário inexistente",
                           f"ID do usuário tentado: {user_id}")
    except Exception as e:
        flash(request, f"Ocorreu um erro ao inativar o usuário: {e}", "danger")
        log_action(admin_user_id, "Erro ao inativar usuário", f"ID do usuário: {user_id}. Erro: {e}")
    return _redirect("/admin/usuarios_desativados")


@router.post("/usuarios/{user_id}/excluir", name="admins.excluir_usuario")
async def excluir_usuario(request: Request, user_id: int, _=Depends(require_admin)):
    admin_user_id = request.session.get("user_id")
    try:
        found = False
        deleted = 0
        user_name_del = user_email_del = None
        with session_scope() as s:
            user = s.query(User).filter(User.id == user_id).first()
            if user:
                found = True
                if admin_user_id == user_id:
                    flash(request, "Você não pode excluir sua própria conta.", "danger")
                    log_action(admin_user_id, "Tentativa de auto-exclusão negada",
                               f"ID: {user_id}, Nome: {user.name}")
                    return _redirect("/admin/usuarios_ativos")
                user_name_del, user_email_del = user.name, user.email
                s.query(Upload).filter(Upload.user_id == user_id).delete(synchronize_session=False)
                s.query(Log).filter(Log.user_id == user_id).delete(synchronize_session=False)
                deleted = s.query(User).filter(User.id == user_id).delete(synchronize_session=False)
            else:
                flash(request, "Usuário não encontrado para exclusão.", "warning")
                log_action(admin_user_id, "Tentativa de exclusão de usuário inexistente (pré-verificação)",
                           f"ID do usuário tentado: {user_id}")

        if found and deleted > 0:
            flash(request, "Usuário excluído com sucesso!", "success")
            log_action(admin_user_id, "Usuário Excluído",
                       f"ID: {user_id}, Nome: {user_name_del}, Email: {user_email_del}")
            input_user_dir = os.path.join(get_setting("ALPHAFOLD_INPUT_BASE") or "", user_name_del).replace("\\", "/")
            output_user_dir = os.path.join(get_setting("ALPHAFOLD_OUTPUT_BASE") or "", user_name_del).replace("\\", "/")
            if input_user_dir and os.path.exists(input_user_dir):
                shutil.rmtree(input_user_dir)
                log_action(admin_user_id, "Arquivos de Input do Usuário Excluídos", f"Caminho: {input_user_dir}")
            if output_user_dir and os.path.exists(output_user_dir):
                shutil.rmtree(output_user_dir)
                log_action(admin_user_id, "Arquivos de Output do Usuário Excluídos", f"Caminho: {output_user_dir}")
        elif found and deleted == 0:
            flash(request, "Usuário não encontrado para exclusão.", "warning")
    except Exception as e:
        flash(request, f"Ocorreu um erro ao excluir o usuário: {e}", "danger")
        log_action(admin_user_id, "Erro ao excluir usuário", f"ID do usuário: {user_id}. Erro: {e}")
    return _redirect("/admin/usuarios_pendentes")


@router.post("/usuarios/{user_id}/admin", name="admins.toggle_admin")
async def toggle_admin(request: Request, user_id: int, _=Depends(require_admin)):
    admin_user_id = request.session.get("user_id")
    try:
        with session_scope() as s:
            user = s.query(User).filter(User.id == user_id).first()
            if user:
                new_status = 0 if user.is_admin == 1 else 1
                user.is_admin = new_status
                if new_status == 1:
                    flash(request, f"Usuário {user.name} agora é um administrador.", "success")
                    log_action(admin_user_id, "Privilégios de Administrador Concedidos",
                               f"ID: {user_id}, Nome: {user.name}, Email: {user.email}")
                else:
                    flash(request, f"Privilégios de administrador de {user.name} removidos.", "info")
                    log_action(admin_user_id, "Privilégios de Administrador Removidos",
                               f"ID: {user_id}, Nome: {user.name}, Email: {user.email}")
            else:
                flash(request, "Usuário não encontrado.", "danger")
                log_action(admin_user_id, "Tentativa de toggle admin em usuário inexistente",
                           f"ID do usuário tentado: {user_id}")
    except Exception as e:
        flash(request, f"Ocorreu um erro ao alternar o status de administrador: {e}", "danger")
        log_action(admin_user_id, "Erro ao alternar status de administrador", f"ID do usuário: {user_id}. Erro: {e}")
    return _redirect("/admin/usuarios_ativos")
