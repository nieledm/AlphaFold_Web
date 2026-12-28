from flask import render_template, session, redirect, url_for, flash, request, jsonify, current_app
from sqlalchemy import func
from db import session_scope
from models import Upload, User
from apps.logs.utils import log_action
from .utils import get_system_status, get_job_counts, get_pending_jobs, parse_system_status, get_slurm_job_status, check_job_completed_on_server
from datetime import datetime, timedelta

from flask import Blueprint
monitor_bp = Blueprint('monitor', __name__, template_folder='../../templates')

from config import ALPHAFOLD_SSH_HOST, ALPHAFOLD_SSH_PORT, ALPHAFOLD_SSH_USER

@monitor_bp.route('/status')
def status():
    if not session.get('is_admin'):
        flash('Acesso não autorizado.', 'danger')
        return redirect(url_for('users.dashboard'))
    
    try:
        # Status do sistema
        raw_status = get_system_status(ALPHAFOLD_SSH_HOST, ALPHAFOLD_SSH_PORT, ALPHAFOLD_SSH_USER)
        status = parse_system_status(raw_status)
        
        # Contagens do banco
        with session_scope() as s:
            running_rows = (s.query(Upload.base_name, Upload.job_id, Upload.created_at,
                                    User.name.label('user_name'))
                            .join(User, Upload.user_id == User.id)
                            .filter(Upload.status == 'PROCESSANDO')
                            .order_by(Upload.created_at.desc()).all())
            running_jobs = [dict(r._mapping) for r in running_rows]

            pending_rows = (s.query(Upload.id, Upload.base_name, Upload.job_id,
                                    Upload.created_at, User.name.label('user_name'))
                            .join(User, Upload.user_id == User.id)
                            .filter(Upload.status == 'PENDENTE')
                            .order_by(Upload.created_at.asc()).all())
            pending_jobs = [dict(r._mapping) for r in pending_rows]

            total_jobs = s.query(func.count()).select_from(Upload).scalar()
            completed_count = s.query(func.count()).select_from(Upload).filter(Upload.status == 'COMPLETO').scalar()
            error_count = s.query(func.count()).select_from(Upload).filter(Upload.status == 'ERRO').scalar()
        
        # Contar jobs Slurm por status
        slurm_running_count = len([j for j in status.get('slurm_queue', []) if j.get('state') in ['RUNNING', 'R']])
        slurm_pending_count = len([j for j in status.get('slurm_queue', []) if j.get('state') in ['PENDING', 'PD']])
        
        return render_template('status_page.html',
                               titulo='Status do Servidor',
                               active_page='status',
                               nome_usuario=session.get('user_name', 'Admin'),
                               status=status,
                               running_jobs_list=[dict(job) for job in running_jobs],
                               pending_jobs_list=[dict(job) for job in pending_jobs],
                               running_count=len(running_jobs),
                               total_jobs=total_jobs,
                               completed_count=completed_count,
                               error_count=error_count,
                               slurm_running_count=slurm_running_count,
                               slurm_pending_count=slurm_pending_count)
        
    except Exception as e:
        current_app.logger.error(f"Erro ao obter status: {e}")
        return render_template('status_page.html',
                               titulo='Status do Servidor',
                               active_page='status',
                               nome_usuario=session.get('user_name', 'Admin'),
                               status={},
                               error=str(e))

@monitor_bp.route('/cancel/<base_name>', methods=['POST']) 
def cancel_job(base_name):
    """Cancela jobs como usuário padrão"""
    if not session.get('is_admin'):
        flash("Acesso negado", "danger")
        return redirect(url_for('monitor.status'))

    with session_scope() as s:
        s.query(Upload).filter(Upload.base_name == base_name,
                               Upload.status == 'PENDENTE').update({Upload.status: 'CANCELADO'})

    log_action(session.get("user_id"), "Job cancelado", base_name)
    flash(f"Job {base_name} cancelado.", "info")
    return redirect(url_for('monitor.status'))

@monitor_bp.route('/force_cancel/<base_name>', methods=['POST'])
def force_cancel_job(base_name):
    """Cancela jobs como admin"""
    if not session.get('is_admin'):
        flash("Acesso negado", "danger")
        return redirect(url_for('monitor.status'))

    with session_scope() as s:
        job = (s.query(Upload.id)
                 .filter(Upload.base_name == base_name, Upload.status == 'PROCESSANDO')
                 .first())
        if not job:
            flash("Job não encontrado ou não está em processamento.", "warning")
            return redirect(url_for('monitor.status'))

        # Marcar como CANCELADO à força
        s.query(Upload).filter(Upload.base_name == base_name).update({Upload.status: 'CANCELADO'})

    log_action(session.get("user_id"), "Cancelamento forçado", base_name)
    flash(f"Job {base_name} cancelado à força.", "info")
    return redirect(url_for('monitor.status'))


@monitor_bp.route('/increase_priority/<base_name>', methods=['POST'])
def increase_priority(base_name):
    """Dá prioridade para algum job em espera"""
    if not session.get('is_admin'):
        flash("Acesso negado", "danger")
        return redirect(url_for('monitor.status'))

    with session_scope() as s:
        s.query(Upload).filter(Upload.base_name == base_name,
                               Upload.status == 'PENDENTE').update(
            {Upload.priority: Upload.priority + 1})

    log_action(session.get("user_id"), "Prioridade aumentada", base_name)
    flash(f"Prioridade do job {base_name} aumentada.", "info")
    return redirect(url_for('monitor.status'))

@monitor_bp.route('/update_max_containers', methods=['POST'])
def update_max_containers():
    if not session.get("is_admin"):
        flash("Acesso negado", "danger")
        return redirect(url_for('monitor.status'))

    try:
        new_value = int(request.form.get("max_containers"))
        if new_value < 1:
            raise ValueError
        # set_max_containers(new_value)
        flash("Valor atualizado com sucesso.", "success")
    except:
        flash("Valor inválido.", "danger")

    return redirect(url_for('monitor.status'))

@monitor_bp.route('/admin/cleanup_stuck_jobs', methods=['POST'])
def cleanup_stuck_jobs():
    """Limpa jobs presos manualmente"""
    if not session.get('is_admin'):
        flash('Acesso negado', 'danger')
        return redirect(url_for('monitor.status'))
    
    try:
        with session_scope() as s:
            stuck_count = (s.query(func.count()).select_from(Upload)
                           .filter(Upload.status == 'PROCESSANDO').scalar())
            s.query(Upload).filter(Upload.status == 'PROCESSANDO').update({Upload.status: 'PENDENTE'})

        flash(f'{stuck_count} jobs presos foram resetados para PENDENTE', 'success')
        log_action(session.get('user_id'), 'Cleanup manual', f'Resetados {stuck_count} jobs')
        
    except Exception as e:
        flash(f'Erro ao limpar jobs: {e}', 'danger')
    
    return redirect(url_for('monitor.status'))

@monitor_bp.route('/debug_queue')
def debug_queue():
    """Endpoint para debug da fila de jobs"""
    with session_scope() as s:
        status_rows = (s.query(Upload.status, func.count().label('count'))
                         .group_by(Upload.status).all())
        status_counts = {status: count for status, count in status_rows}

        recent_rows = (s.query(Upload.base_name, Upload.status, Upload.job_id,
                               Upload.created_at, Upload.user_id)
                         .order_by(Upload.created_at.desc()).limit(10).all())
        recent_jobs = [dict(r._mapping) for r in recent_rows]

    # Obter status atual do Slurm
    from apps.monitor.utils import get_slurm_queue
    slurm_queue = get_slurm_queue()

    return jsonify({
        'status_counts': status_counts,
        'recent_jobs': recent_jobs,
        'slurm_queue': slurm_queue,
        'total_jobs': len(slurm_queue)
    })

# Adicione estas rotas ao seu blueprint de monitor

@monitor_bp.route('/cancel-slurm-job/<job_id>', methods=['POST'])
def cancel_slurm_job(job_id):
    """Cancela um job no Slurm"""
    if not session.get('is_admin'):
        flash('Não autorizado', 'danger')
        return redirect(url_for('monitor.status'))
    
    try:
        # Cancela no Slurm
        import subprocess
        result = subprocess.run(['scancel', job_id], capture_output=True, text=True)
        
        if result.returncode == 0:
            # Atualiza status no banco
            with session_scope() as s:
                s.query(Upload).filter(Upload.job_id == job_id).update(
                    {Upload.status: 'CANCELADO', Upload.updated_at: datetime.now().isoformat()})

            flash(f'Job {job_id} cancelado com sucesso', 'success')
        else:
            flash(f'Erro ao cancelar job: {result.stderr}', 'danger')
            
    except Exception as e:
        flash(f'Erro: {str(e)}', 'danger')
    
    return redirect(url_for('monitor.status'))

@monitor_bp.route('/prioritize-slurm-job/<job_id>', methods=['POST'])
def prioritize_slurm_job(job_id):
    """Prioriza um job no Slurm (admin only)"""
    if not session.get('is_admin'):
        flash('Não autorizado', 'danger')
        return redirect(url_for('monitor.status'))
    
    try:
        # No Slurm, pode-se usar 'scontrol hold' e 'release' para gerenciar prioridade
        # Ou ajustar a data no banco para prioridade no sistema
        with session_scope() as s:
            s.query(Upload).filter(Upload.job_id == job_id).update(
                {Upload.created_at: (datetime.now() - timedelta(days=365)).isoformat()})

        flash(f'Job {job_id} priorizado', 'success')
        
    except Exception as e:
        flash(f'Erro: {str(e)}', 'danger')
    
    return redirect(url_for('monitor.status'))

@monitor_bp.route('/api/slurm/queue')
def api_slurm_queue():
    """API para obter fila Slurm"""
    if not session.get('is_admin'):
        return jsonify({'error': 'Não autorizado'}), 403
    
    from apps.monitor.utils import get_slurm_queue
    queue = get_slurm_queue()
    
    return jsonify({
        'slurm_queue': queue
    })

@monitor_bp.route('/admin/emergency_fix', methods=['GET'])
def emergency_fix_page():
    """Página de emergência para fix manual"""
    if not session.get('is_admin'):
        flash('Acesso negado', 'danger')
        return redirect(url_for('monitor.status'))
    
    with session_scope() as s:
        stuck_rows = (s.query(Upload.id, Upload.base_name, Upload.job_id,
                              Upload.status, Upload.created_at, Upload.user_id)
                        .filter(Upload.status.in_(['PROCESSANDO', 'PENDENTE']))
                        .order_by(Upload.created_at.desc()).all())
        stuck_jobs = [dict(r._mapping) for r in stuck_rows]

    return render_template('emergency_fix.html',
                         titulo='Fix de Emergência',
                         active_page='status',
                         nome_usuario=session.get('user_name', 'Admin'),
                         stuck_jobs=stuck_jobs)

@monitor_bp.route('/admin/force_update_status', methods=['POST'])
def force_update_status():
    """Força atualização de status manual"""
    if not session.get('is_admin'):
        return jsonify({'error': 'Acesso negado'}), 403
    
    data = request.get_json()
    job_id = data.get('job_id')
    new_status = data.get('status')
    base_name = data.get('base_name')
    
    try:
        with session_scope() as s:
            s.query(Upload).filter(Upload.id == job_id).update(
                {Upload.status: new_status, Upload.updated_at: datetime.now().isoformat()})

        # Log
        log_action(session.get('user_id'), f'Status forçado para {new_status}', base_name)
        
        return jsonify({'success': True, 'message': f'Job {base_name} atualizado para {new_status}'})
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@monitor_bp.route('/admin/cancel_job_ssh', methods=['POST'])
def cancel_job_ssh():
    """Cancela job via SSH direto"""
    if not session.get('is_admin'):
        return jsonify({'error': 'Acesso negado'}), 403
    
    data = request.get_json()
    slurm_job_id = data.get('job_id')
    base_name = data.get('base_name')

    # Hardening: job_id entra em comando remoto; exige numerico (evita injecao de shell).
    if not (slurm_job_id and str(slurm_job_id).strip().isdigit()):
        return jsonify({'error': 'job_id inválido'}), 400

    try:
        # Conecta via SSH e cancela
        from conections import get_ssh_connection
        ssh = get_ssh_connection()
        
        # Tenta cancelar
        cancel_cmd = f"scancel {slurm_job_id}"
        stdin, stdout, stderr = ssh.exec_command(cancel_cmd)
        exit_status = stdout.channel.recv_exit_status()
        
        ssh.close()
        
        if exit_status == 0:
            # Atualiza no banco
            with session_scope() as s:
                s.query(Upload).filter(Upload.job_id == slurm_job_id).update(
                    {Upload.status: 'CANCELADO', Upload.updated_at: datetime.now().isoformat()})

            log_action(session.get('user_id'), 'Job cancelado via SSH', f'{base_name} (Slurm: {slurm_job_id})')
            
            return jsonify({'success': True, 'message': f'Job {slurm_job_id} cancelado com sucesso'})
        else:
            error_msg = stderr.read().decode()
            return jsonify({'error': f'Falha ao cancelar: {error_msg}'}), 500
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500