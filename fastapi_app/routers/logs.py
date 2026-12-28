"""Rotas de logs do sistema (FastAPI) — equivalentes ao logs_bp."""
import os
import json
import tempfile
import zipfile
from datetime import datetime, timedelta

import pytz
from fastapi import APIRouter, Request, Depends
from fastapi.responses import RedirectResponse, FileResponse
from sqlalchemy import or_

from db import session_scope
from models import Log, User
from apps.logs.utils import log_action
from fastapi_app.core import render, flash, require_admin

router = APIRouter()


def _redirect(location):
    return RedirectResponse(location, status_code=303)


@router.get("/admin/view_logs", name="logs.view_logs")
async def view_logs(request: Request, _=Depends(require_admin)):
    qp = request.query_params
    search_query = qp.get("search", "").strip()
    user_id_filter = qp.get("user_id_filter", "").strip()
    user_name_filter = qp.get("user_name_filter", "").strip()
    start_date = qp.get("start_date", "").strip()
    end_date = qp.get("end_date", "").strip()

    logs = []
    try:
        with session_scope() as s:
            q = (s.query(Log.id, Log.user_id, User.name.label("user_name"),
                         Log.action, Log.timestamp, Log.details)
                 .outerjoin(User, Log.user_id == User.id))
            if search_query:
                like = f"%{search_query}%"
                q = q.filter(or_(Log.action.like(like), Log.details.like(like)))
            if user_name_filter:
                q = q.filter(User.name.like(f"%{user_name_filter}%"))
            if user_id_filter:
                try:
                    q = q.filter(Log.user_id == int(user_id_filter))
                except ValueError:
                    flash(request, "ID do usuário para filtro inválido.", "danger")
                    user_id_filter = ""
            if start_date:
                q = q.filter(Log.timestamp >= start_date + " 00:00:00")
            if end_date:
                q = q.filter(Log.timestamp <= end_date + " 23:59:59")
            q = q.order_by(Log.timestamp.desc(), Log.id.desc())
            logs = [dict(r._mapping) for r in q.all()]
    except Exception as e:
        flash(request, f"Ocorreu um erro ao buscar os logs: {e}", "danger")

    return render(request, "logs.html", titulo="Logs do Sistema", logs=logs,
                  search_query=search_query, user_name_filter=user_name_filter,
                  user_id_filter=user_id_filter, start_date=start_date,
                  end_date=end_date, active_page="logs")


@router.post("/admin/clear_logs", name="logs.clear_logs")
async def clear_logs(request: Request, _=Depends(require_admin)):
    admin_user_id = request.session.get("user_id")
    form = await request.form()
    days_old = form.get("days_old")
    action_type = form.get("action_type", "").strip()
    clear_start_date = form.get("clear_start_date", "").strip()
    clear_end_date = form.get("clear_end_date", "").strip()

    try:
        with session_scope() as s:
            q = s.query(Log)
            details_for_log = []
            if days_old == "all":
                details_for_log.append("Todos os logs")
            elif days_old == "dates":
                if not clear_start_date or not clear_end_date:
                    flash(request, "Por favor, forneça as datas de início e fim para a limpeza por intervalo.", "warning")
                    return _redirect("/admin/view_logs")
                q = q.filter(Log.timestamp >= clear_start_date + " 00:00:00")
                q = q.filter(Log.timestamp <= clear_end_date + " 23:59:59")
                details_for_log += [f"De: {clear_start_date}", f"Até: {clear_end_date}"]
            elif days_old and days_old.isdigit() and int(days_old) > 0:
                tz = pytz.timezone("America/Sao_Paulo")
                cutoff = (datetime.now(tz) - timedelta(days=int(days_old))).strftime("%Y-%m-%d %H:%M:%S")
                q = q.filter(Log.timestamp < cutoff)
                details_for_log.append(f"Mais antigos que {int(days_old)} dias")

            if action_type:
                q = q.filter(Log.action.like(f"%{action_type}%"))
                details_for_log.append(f"Ação: {action_type}")

            if not days_old and not action_type:
                flash(request, "Por favor, selecione uma opção de limpeza por data ou insira um tipo de ação.", "warning")
                return _redirect("/admin/view_logs")

            rows_deleted = q.delete(synchronize_session=False)

        flash(request, f"Foram removidos {rows_deleted} logs com sucesso!", "success")
        log_action(admin_user_id, "Logs Limpos",
                   f"Removidos {rows_deleted} logs. Critérios: {'; '.join(details_for_log) if details_for_log else 'Nenhum específico'}")
    except Exception as e:
        flash(request, f"Ocorreu um erro ao limpar os logs: {e}", "danger")

    return _redirect("/admin/view_logs")


@router.post("/admin/export_logs", name="logs.export_logs")
async def export_logs(request: Request, _=Depends(require_admin)):
    try:
        with session_scope() as s:
            rows = (s.query(Log.id, Log.user_id, Log.action, Log.timestamp, Log.details)
                      .order_by(Log.timestamp.desc()).all())
            logs_data = [dict(r._mapping) for r in rows]

        json_path = tempfile.NamedTemporaryFile(delete=False, suffix=".json", mode="w", encoding="utf-8").name
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(logs_data, f, indent=4, ensure_ascii=False)

        zip_path = tempfile.NamedTemporaryFile(delete=False, suffix=".zip").name
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(json_path, os.path.basename(json_path))
        os.remove(json_path)

        return FileResponse(zip_path, media_type="application/zip",
                            filename="system_logs.zip")
    except Exception as e:
        flash(request, f"Ocorreu um erro ao exportar os logs: {e}", "danger")
        return _redirect("/admin/view_logs")
