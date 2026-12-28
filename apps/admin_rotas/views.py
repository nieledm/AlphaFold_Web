from flask import render_template, redirect, url_for, flash, request, session
import os
import shutil
from sqlalchemy import or_

from db import session_scope
from models import User, Upload, Log
from apps.logs.utils import log_action
from apps.autentication.utils import admin_required, login_required
from apps.configuration.settings_store import get_setting
from apps.emails.utils import send_activation_email

from flask import Blueprint
admins_bp = Blueprint('admins', __name__, template_folder='templates')

# ==============================================================
# ROTAS DE ADMINISTRAÇÃO
# ==============================================================
@admins_bp.route('/admin/usuarios_ativos')
def usuarios_ativos():
    """Lista usuários ativos"""
    if not session.get('is_admin'):
        flash('Acesso não autorizado.', 'danger')
        return redirect(url_for('users.dashboard'))

    search_query = request.args.get('search', '')

    with session_scope() as s:
        like = f'%{search_query}%'
        usuarios_ativos = (s.query(User)
                           .filter(User.is_active == 1,
                                   or_(User.name.like(like), User.email.like(like)))
                           .order_by(User.name.asc())
                           .all())

    return render_template('usuarios_ativos.html',
                         titulo='Usuários Ativos',
                         active_page='ativos',
                         usuarios_ativos=usuarios_ativos,
                         search_query=search_query,
                         nome_usuario=session.get('user_name', 'Usuário'))

@admins_bp.route('/admin/usuarios_pendentes')
def usuarios_pendentes():
    """Lista usuários pendentes de aprovação"""
    if not session.get('is_admin'):
        flash('Acesso não autorizado.', 'danger')
        return redirect(url_for('users.dashboard'))

    search_query = request.args.get('search', '')

    with session_scope() as s:
        like = f'%{search_query}%'
        usuarios_pendentes = (s.query(User)
                              .filter(User.is_active == 0,
                                      or_(User.name.like(like), User.email.like(like)))
                              .order_by(User.name.asc())
                              .all())

    return render_template('usuarios_pendentes.html',
                         titulo='Usuários Pendentes de Ativação',
                         active_page='pendentes',
                         usuarios_pendentes=usuarios_pendentes,
                         search_query=search_query,
                         nome_usuario=session.get('user_name', 'Usuário'))

@admins_bp.route('/admin/usuarios_desativados')
def usuarios_desativados():
    """Lista usuários desativados"""
    if not session.get('is_admin'):
        flash('Acesso não autorizado.', 'danger')
        return redirect(url_for('users.dashboard'))

    search_query = request.args.get('search', '')

    with session_scope() as s:
        like = f'%{search_query}%'
        usuarios_desativados = (s.query(User)
                                .filter(User.is_active == 2,
                                        or_(User.name.like(like), User.email.like(like)))
                                .order_by(User.name.asc())
                                .all())

    return render_template('usuarios_desativados.html',
                         titulo='Usuários Desativados',
                         active_page='desativados',
                         usuarios_desativados=usuarios_desativados,
                         search_query=search_query,
                         nome_usuario=session.get('user_name', 'Usuário'))

@admins_bp.route('/admin/aprovar/<int:user_id>', methods=['POST'])
def aprovar_usuario(user_id):
    """Aprova um usuário pendente"""
    admin_user_id = session.get('user_id')
    if not session.get('is_admin'):
        flash('Acesso não autorizado.', 'danger')
        log_action(admin_user_id, 'Tentativa de acesso não autorizado', f'Rota: aprovar_usuario para ID {user_id}')
        return redirect(url_for('users.dashboard'))

    try:
        nome = None
        email = None
        with session_scope() as s:
            user = s.query(User).filter(User.id == user_id).first()
            if user:
                if user.is_active == 1:
                    flash(f"Usuário {user.name} já está ativo.", 'info')
                    log_action(admin_user_id, 'Tentativa de aprovação de usuário já ativo', f'ID: {user_id}, Nome: {user.name}, Email: {user.email}')
                    return redirect(url_for('admins.usuarios_ativos'))

                user.is_active = 1
                nome, email = user.name, user.email
            else:
                flash('Usuário não encontrado!', 'error')
                log_action(admin_user_id, 'Tentativa de aprovação de usuário inexistente', f'ID do usuário tentado: {user_id}')

        # fora do with: a mudança ja foi commitada antes de notificar por e-mail
        if nome is not None:
            send_activation_email(email, nome)
            flash(f'Usuário {nome} ativado com sucesso!', 'success')
            log_action(admin_user_id, 'Usuário Aprovado', f'ID: {user_id}, Nome: {nome}, Email: {email}')

    except Exception as e:
        flash(f'Ocorreu um erro ao aprovar o usuário: {e}', 'danger')
        log_action(admin_user_id, 'Erro ao aprovar usuário', f'ID do usuário: {user_id}. Erro: {e}')

    return redirect(url_for('admins.usuarios_ativos'))

@admins_bp.route('/admin/inativar/<int:user_id>', methods=['POST'])
def inativar_usuario(user_id):
    """Inativa um usuário"""
    admin_user_id = session.get('user_id')
    if not session.get('is_admin'):
        flash('Acesso não autorizado.', 'danger')
        log_action(admin_user_id, 'Tentativa de acesso não autorizado', f'Rota: inativar_usuario para ID {user_id}')
        return redirect(url_for('users.dashboard'))

    try:
        with session_scope() as s:
            user = s.query(User).filter(User.id == user_id).first()
            if user:
                if user.is_active == 2:
                    flash(f"Usuário {user.name} já está inativado.", 'info')
                    log_action(admin_user_id, 'Tentativa de inativar usuário já inativado', f'ID: {user_id}, Nome: {user.name}, Email: {user.email}')
                    return redirect(url_for('admins.usuarios_desativados'))

                user.is_active = 2
                flash(f'Usuário {user.name} desativado com sucesso!', 'warning')
                log_action(admin_user_id, 'Usuário Desativado', f'ID: {user_id}, Nome: {user.name}, Email: {user.email}')
            else:
                flash('Usuário não encontrado!', 'error')
                log_action(admin_user_id, 'Tentativa de inativação de usuário inexistente', f'ID do usuário tentado: {user_id}')

    except Exception as e:
        flash(f'Ocorreu um erro ao inativar o usuário: {e}', 'danger')
        log_action(admin_user_id, 'Erro ao inativar usuário', f'ID do usuário: {user_id}. Erro: {e}')

    return redirect(url_for('admins.usuarios_desativados'))


@admins_bp.route('/usuarios/<int:user_id>/excluir', methods=['POST'])
def excluir_usuario(user_id):
    """Exclui um usuário (pendente, ativo, ou desativado) e seus dados associados."""
    admin_user_id = session.get('user_id')
    if not session.get('is_admin'):
        flash('Acesso não autorizado.', 'danger')
        log_action(admin_user_id, 'Tentativa de acesso não autorizado', f'Rota: excluir_usuario para ID {user_id}')
        return redirect(url_for('user.dashboard'))

    try:
        found = False
        deleted = 0
        user_name_del = None
        user_email_del = None
        with session_scope() as s:
            user = s.query(User).filter(User.id == user_id).first()
            if user:
                found = True
                if admin_user_id == user_id:
                    flash('Você não pode excluir sua própria conta.', 'danger')
                    log_action(admin_user_id, 'Tentativa de auto-exclusão negada', f'ID: {user_id}, Nome: {user.name}')
                    return redirect(url_for('admins.usuarios_ativos'))  # ou onde for mais apropriado

                user_name_del = user.name
                user_email_del = user.email

                s.query(Upload).filter(Upload.user_id == user_id).delete(synchronize_session=False)
                s.query(Log).filter(Log.user_id == user_id).delete(synchronize_session=False)
                deleted = s.query(User).filter(User.id == user_id).delete(synchronize_session=False)
            else:
                flash('Usuário não encontrado para exclusão.', 'warning')
                log_action(admin_user_id, 'Tentativa de exclusão de usuário inexistente (pré-verificação)', f'ID do usuário tentado: {user_id}')

        if found and deleted > 0:
            flash('Usuário excluído com sucesso!', 'success')
            log_action(admin_user_id, 'Usuário Excluído', f'ID: {user_id}, Nome: {user_name_del}, Email: {user_email_del}')

            user_folder_name = user_name_del
            input_user_dir = os.path.join(get_setting("ALPHAFOLD_INPUT_BASE"), user_folder_name).replace("\\", "/")
            output_user_dir = os.path.join(get_setting("ALPHAFOLD_OUTPUT_BASE"), user_folder_name).replace("\\", "/")

            if os.path.exists(input_user_dir):
                shutil.rmtree(input_user_dir)
                log_action(admin_user_id, 'Arquivos de Input do Usuário Excluídos', f'Caminho: {input_user_dir}')
            if os.path.exists(output_user_dir):
                shutil.rmtree(output_user_dir)
                log_action(admin_user_id, 'Arquivos de Output do Usuário Excluídos', f'Caminho: {output_user_dir}')

        elif found and deleted == 0:
            flash('Usuário não encontrado para exclusão.', 'warning')
            log_action(admin_user_id, 'Tentativa de exclusão de usuário inexistente', f'ID do usuário tentado: {user_id}')

    except Exception as e:  # Captura erros de integridade e outros
        flash(f'Ocorreu um erro ao excluir o usuário: {e}', 'danger')
        log_action(admin_user_id, 'Erro ao excluir usuário', f'ID do usuário: {user_id}. Erro: {e}')

    return redirect(url_for('admins.usuarios_pendentes'))

@admins_bp.route('/usuarios/<int:user_id>/admin', methods=['POST'])
def toggle_admin(user_id):
    """Alterna status de administrador de um usuário."""
    admin_user_id = session.get('user_id')

    if not session.get('is_admin'):
        flash('Acesso não autorizado.', 'danger')
        log_action(admin_user_id, 'Tentativa de acesso não autorizado', f'Rota: toggle_admin para ID {user_id}')
        return redirect(url_for('users.dashboard'))

    try:
        with session_scope() as s:
            user = s.query(User).filter(User.id == user_id).first()
            if user:
                current_status = user.is_admin
                new_status = 0 if current_status == 1 else 1

                user.is_admin = new_status

                if new_status == 1:
                    flash(f'Usuário {user.name} agora é um administrador.', 'success')
                    log_action(admin_user_id, 'Privilégios de Administrador Concedidos', f'ID: {user_id}, Nome: {user.name}, Email: {user.email}')
                else:
                    flash(f'Privilégios de administrador de {user.name} removidos.', 'info')
                    log_action(admin_user_id, 'Privilégios de Administrador Removidos', f'ID: {user_id}, Nome: {user.name}, Email: {user.email}')
            else:
                flash('Usuário não encontrado.', 'danger')
                log_action(admin_user_id, 'Tentativa de toggle admin em usuário inexistente', f'ID do usuário tentado: {user_id}')

    except Exception as e:
        flash(f'Ocorreu um erro ao alternar o status de administrador: {e}', 'danger')
        log_action(admin_user_id, 'Erro ao alternar status de administrador', f'ID do usuário: {user_id}. Erro: {e}')

    return redirect(url_for('admins.usuarios_ativos'))
