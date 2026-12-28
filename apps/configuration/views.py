from flask import Blueprint, render_template, request, flash, redirect, url_for, session

from apps.configuration.settings_store import (
    EDITABLE_KEYS, get_effective_settings, set_setting,
)
from apps.logs.utils import log_action

config_bp = Blueprint('config', __name__)


@config_bp.route('/admin/settings', methods=['GET', 'POST'])
def settings():
    if not session.get('is_admin'):
        flash('Acesso não autorizado.', 'danger')
        return redirect(url_for('users.dashboard'))

    if request.method == 'POST':
        changed = []
        for key in EDITABLE_KEYS:
            if key in request.form:
                new_value = request.form.get(key, '').strip()
                set_setting(key, new_value)
                changed.append(key)
        flash('Configurações salvas no banco com sucesso!', 'success')
        log_action(session.get('user_id'), 'Configurações atualizadas',
                   ', '.join(changed) if changed else 'nenhuma alteração')
        return redirect(url_for('config.settings'))

    settings_list = get_effective_settings()
    return render_template('settings.html',
                           titulo='Configurações do Sistema',
                           active_page='settings',
                           nome_usuario=session.get('user_name', 'Usuário'),
                           settings_list=settings_list)
