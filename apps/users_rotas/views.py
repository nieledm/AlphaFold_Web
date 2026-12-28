from flask import render_template, redirect, url_for, flash, session, jsonify
from db import session_scope
from models import Upload
from apps.slurm.validation import safe_component

from flask import Blueprint
users_bp = Blueprint('users', __name__, template_folder='templates')

# ==============================================================
# ROTAS DE USUÁRIO
# ==============================================================
@users_bp.route('/dashboard')
def dashboard():
    """Painel principal do usuário"""
    if 'user_id' not in session:
        flash('Por favor, faça login primeiro.', 'warning')
        return redirect(url_for('aut.login'))

    with session_scope() as s:
        uploads = (s.query(Upload)
                     .filter(Upload.user_id == session['user_id'])
                     .order_by(Upload.created_at.desc())
                     .all())

    return render_template('dashboard.html',
                           nome_usuario=session.get('user_name', 'Usuário'),
                           uploads=uploads,
                           active_page='dashboard')


@users_bp.route('/dashboard/job/<base_name>/log')
def job_log(base_name):
    """
    Retorna (JSON) o status e o log de erro de um job do PRÓPRIO usuário.
    A consulta é sempre escopada por user_id, então ninguém vê o log de outro.
    """
    if 'user_id' not in session:
        return jsonify({'error': 'Não autenticado'}), 401

    try:
        base_name = safe_component(base_name, 'base_name')
    except ValueError:
        return jsonify({'error': 'Identificador inválido'}), 400

    with session_scope() as s:
        up = (s.query(Upload)
                .filter(Upload.base_name == base_name,
                        Upload.user_id == session['user_id'])
                .first())
        if not up:
            return jsonify({'error': 'Job não encontrado'}), 404

        return jsonify({
            'base_name': base_name,
            'status': up.status,
            'error_log': up.error_log or '',
            'updated_at': up.updated_at,
        })


@users_bp.route('/aviso/<int:aviso_id>')
def aviso(aviso_id):
    """Exibe mensagens de aviso"""
    avisos = {
        1: "Um email de confimação foi enviado para o endereço de email cadastrado. Por favor, verifique a sua caixa de entrada (ou spam) para confirmar o seu e-mail.",
        2: "Seu e-mail foi confirmado! Agora é só aguardar a aprovação do administrador.",
        3: "A sua conta foi ativada com sucesso!",
    }
    return render_template('base_avisos.html', aviso_mensagem=avisos.get(aviso_id, "Aviso desconhecido."))

@users_bp.route('/sobre')
def sobre():
    return render_template('sobre.html',
                           active_page='sobre',
                           nome_usuario=session.get('user_name', 'Usuário'))
