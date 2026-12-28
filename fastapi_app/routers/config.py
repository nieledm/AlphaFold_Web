"""Rota de configuração do sistema (FastAPI) — equivalente ao config_bp."""
from fastapi import APIRouter, Request, Depends
from fastapi.responses import RedirectResponse

from apps.configuration.settings_store import EDITABLE_KEYS, get_effective_settings, set_setting
from apps.logs.utils import log_action
from fastapi_app.core import render, flash, require_admin

router = APIRouter()


@router.api_route("/admin/settings", methods=["GET", "POST"], name="config.settings")
async def settings(request: Request, _=Depends(require_admin)):
    if request.method == "POST":
        form = await request.form()
        changed = []
        for key in EDITABLE_KEYS:
            if key in form:
                set_setting(key, (form.get(key) or "").strip())
                changed.append(key)
        flash(request, "Configurações salvas no banco com sucesso!", "success")
        log_action(request.session.get("user_id"), "Configurações atualizadas",
                   ", ".join(changed) if changed else "nenhuma alteração")
        return RedirectResponse("/admin/settings", status_code=303)

    settings_list = get_effective_settings()
    return render(request, "settings.html", titulo="Configurações do Sistema",
                  active_page="settings", settings_list=settings_list)
