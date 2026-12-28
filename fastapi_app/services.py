"""
Serviços neutros de framework para o app FastAPI: serializer de tokens e e-mail.
Reimplementados aqui (curtos) para NÃO importar config.py/Flask no FastAPI.
"""
import os
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from smtplib import SMTP_SSL

from itsdangerous import URLSafeTimedSerializer

from apps.configuration.settings_store import get_setting
from apps.logs.utils import log_action
from db import session_scope
from models import User

SECRET_KEY = os.getenv("SECRET_KEY")
serializer = URLSafeTimedSerializer(SECRET_KEY)
EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD")


def send_email(to_email, subject, html_content):
    sender = get_setting("EMAIL_SENDER")
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg.attach(MIMEText(html_content, "html"))
    try:
        with SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(sender, EMAIL_PASSWORD)
            server.sendmail(sender, to_email, msg.as_string())
            log_action('', 'Envio de email', 'Sucesso no envio')
        return True
    except Exception as e:
        print(f"Erro ao enviar e-mail: {e}")
        log_action('', 'Envio de email', 'Erro no envio')
        return False


def send_verification_email(name, email, confirm_url):
    html = f"""
    <html><body>
        <p>Olá {name},</p>
        <p>Por favor, confirme seu e-mail clicando no link abaixo:</p>
        <p><a href="{confirm_url}">Confirmar e-mail</a></p>
    </body></html>
    """
    send_email(email, "Confirme seu e-mail", html)


def send_admin_notification(name, email):
    with session_scope() as s:
        admins = s.query(User.email).filter(User.is_admin == 1).all()
    html = f"""
    <html><body>
        <p>Olá,</p>
        <p>O usuário {name} ({email}) confirmou o e-mail para usar o AlphaFold e aguarda aprovação.</p>
        <p>Acesse o painel de administração para aprovar ou rejeitar.</p>
    </body></html>
    """
    for (admin_email,) in admins:
        send_email(admin_email, "Novo usuário aguardando aprovação no AlphaFold", html)


def send_activation_email(user_email, user_name):
    html = f"""
    <html><body>
        <p>Olá {user_name},</p>
        <p>Sua conta foi ativada com sucesso! Agora você pode acessar o sistema.</p>
    </body></html>
    """
    send_email(user_email, "Sua conta no AlphaFold foi ativada", html)


def reset_password_email(email, reset_url):
    html = f"""
    <p>Olá,</p>
    <p>Para redefinir sua senha para o AlphaFold Web, clique no link abaixo:</p>
    <p><a href="{reset_url}">Redefinir senha</a></p>
    """
    send_email(email, "Redefinição de senha - AlphaFold", html)
