from flask import render_template, session, request, redirect, url_for, flash, send_file, session
import os
import json
import tempfile
import zipfile
from datetime import datetime, timedelta
import pytz
from sqlalchemy import or_

from db import session_scope
from models import Log, User
from apps.autentication.utils import admin_required
               
from .utils import log_action

from flask import Blueprint
logs_bp = Blueprint('logs', __name__, template_folder='../../templates')

@logs_bp.route('/admin/view_logs', methods=['GET'])
def view_logs():
    """Exibe os logs do sistema com opções de filtro."""
    admin_user_id = session.get('user_id')
    if not session.get('is_admin'):
        flash('Acesso não autorizado.', 'danger')
        log_action(admin_user_id, 'Tentativa de acesso não autorizado', 'Rota: view_logs')
        return redirect(url_for('users.dashboard'))

    search_query = request.args.get('search', '').strip()
    user_id_filter = request.args.get('user_id_filter', '').strip()
    # action_filter = request.args.get('action_filter', '').strip()
    user_name_filter = request.args.get('user_name_filter', '').strip()
    start_date = request.args.get('start_date', '').strip()
    end_date = request.args.get('end_date', '').strip()

    logs = []
    try:
        with session_scope() as s:
            q = (s.query(
                    Log.id, Log.user_id, User.name.label('user_name'),
                    Log.action, Log.timestamp, Log.details)
                 .outerjoin(User, Log.user_id == User.id))

            if search_query:
                like = f'%{search_query}%'
                q = q.filter(or_(Log.action.like(like), Log.details.like(like)))

            if user_name_filter:
                q = q.filter(User.name.like(f'%{user_name_filter}%'))

            if user_id_filter:
                try:
                    q = q.filter(Log.user_id == int(user_id_filter))
                except ValueError:
                    flash('ID do usuário para filtro inválido.', 'danger')
                    user_id_filter = ''

            if start_date:
                q = q.filter(Log.timestamp >= start_date + " 00:00:00")

            if end_date:
                q = q.filter(Log.timestamp <= end_date + " 23:59:59")

            q = q.order_by(Log.timestamp.desc(), Log.id.desc())
            logs = [dict(r._mapping) for r in q.all()]

    except Exception as e:
        flash(f'Ocorreu um erro ao buscar os logs: {e}', 'danger')

    return render_template('logs.html', 
                           titulo='Logs do Sistema',
                           logs=logs,
                           search_query=search_query,
                           user_name_filter=user_name_filter,
                           user_id_filter=user_id_filter,
                           start_date=start_date,
                           end_date=end_date,
                           active_page='logs',
                           nome_usuario=session.get('user_name', 'Usuário'))

@logs_bp.route('/admin/clear_logs', methods=['POST'])
@admin_required
def clear_logs():
    """Limpa logs do sistema com base em filtros."""
    admin_user_id = session.get('user_id')
    
    days_old = request.form.get('days_old')
    action_type = request.form.get('action_type', '').strip()
    clear_start_date = request.form.get('clear_start_date', '').strip()
    clear_end_date = request.form.get('clear_end_date', '').strip()

    try:
        with session_scope() as s:
            q = s.query(Log)
            details_for_log = []

            if days_old == 'all':
                details_for_log.append('Todos os logs')  # sem filtro: remove tudo
            elif days_old == 'dates':
                if not clear_start_date or not clear_end_date:
                    flash('Por favor, forneça as datas de início e fim para a limpeza por intervalo.', 'warning')
                    return redirect(url_for('logs.view_logs'))
                q = q.filter(Log.timestamp >= clear_start_date + " 00:00:00")
                q = q.filter(Log.timestamp <= clear_end_date + " 23:59:59")
                details_for_log.append(f'De: {clear_start_date}')
                details_for_log.append(f'Até: {clear_end_date}')
            elif days_old and days_old.isdigit() and int(days_old) > 0:
                days_old_int = int(days_old)
                tz = pytz.timezone('America/Sao_Paulo')
                cutoff = (datetime.now(tz) - timedelta(days=days_old_int)).strftime('%Y-%m-%d %H:%M:%S')
                q = q.filter(Log.timestamp < cutoff)
                details_for_log.append(f'Mais antigos que {days_old_int} dias')

            if action_type:
                q = q.filter(Log.action.like(f'%{action_type}%'))
                details_for_log.append(f'Ação: {action_type}')

            if not days_old and not action_type:
                flash('Por favor, selecione uma opção de limpeza por data ou insira um tipo de ação.', 'warning')
                return redirect(url_for('logs.view_logs'))

            rows_deleted = q.delete(synchronize_session=False)

        flash(f'Foram removidos {rows_deleted} logs com sucesso!', 'success')
        log_action(admin_user_id, 'Logs Limpos', f'Removidos {rows_deleted} logs. Critérios: {"; ".join(details_for_log) if details_for_log else "Nenhum específico"}')

    except Exception as e:
        flash(f'Ocorreu um erro ao limpar os logs: {e}', 'danger')

    return redirect(url_for('logs.view_logs'))

@logs_bp.route('/admin/export_logs', methods=['POST'])
def export_logs():
    """Exporta os logs do sistema no formato JSON compactado em ZIP."""
    admin_user_id = session.get('user_id')
    if not session.get('is_admin'):
        flash('Acesso não autorizado.', 'danger')
        log_action(admin_user_id, 'Tentativa de acesso não autorizado', 'Rota: export_logs')
        return redirect(url_for('users.dashboard'))

    logs_data = []
    try:
        with session_scope() as s:
            rows = (s.query(Log.id, Log.user_id, Log.action, Log.timestamp, Log.details)
                      .order_by(Log.timestamp.desc()).all())
            logs_data = [dict(r._mapping) for r in rows]

        json_file_path = tempfile.NamedTemporaryFile(delete=False, suffix='.json', mode='w', encoding='utf-8').name
        with open(json_file_path, 'w', encoding='utf-8') as f:
            json.dump(logs_data, f, indent=4, ensure_ascii=False)

        zip_file_path = tempfile.NamedTemporaryFile(delete=False, suffix='.zip').name
        with zipfile.ZipFile(zip_file_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            zf.write(json_file_path, os.path.basename(json_file_path))

        os.remove(json_file_path)

        return send_file(zip_file_path, mimetype='application/zip',
                         as_attachment=True, download_name='system_logs.zip')

    except Exception as e:
        flash(f'Ocorreu um erro ao exportar os logs: {e}', 'danger')
        return redirect(url_for('logs.view_logs'))