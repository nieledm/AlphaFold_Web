"""Rotas de autenticação (FastAPI) — equivalentes ao aut_bp do Flask."""
from fastapi import APIRouter, Request, Depends
from fastapi.responses import RedirectResponse
from werkzeug.security import generate_password_hash, check_password_hash

from db import session_scope
from models import User
from database import get_user_by_email
from apps.logs.utils import log_action
from apps.autentication.utils import validar_email, validar_nome, validar_senha
from apps.configuration.settings_store import get_setting

from fastapi_app.core import render, flash, require_login
from fastapi_app import services

router = APIRouter()


def _redirect(location):
    return RedirectResponse(location, status_code=303)


@router.get("/", name="aut.index")
async def index(request: Request):
    if request.session.get("user_id"):
        return _redirect("/dashboard")
    return _redirect("/login")


@router.api_route("/login", methods=["GET", "POST"], name="aut.login")
async def login(request: Request):
    if request.method == "POST":
        form = await request.form()
        email = form.get("email", "")
        password = form.get("password", "")

        user = get_user_by_email(email)
        user_id_for_log = user["id"] if user else None

        if user and check_password_hash(user["password"], password):
            request.session["user_id"] = user["id"]
            if user["is_active"] == 0:
                flash(request, "Seu cadastro ainda não foi aprovado.", "warning")
                log_action(user["id"], "Usuário ainda não aprovado")
            elif user["is_active"] == 2:
                flash(request, "Sua conta foi inativada. Contate o administrador.", "danger")
                log_action(user["id"], "Usuário com conta inativada")
            elif user["is_active"] == 1:
                request.session["user_id"] = user["id"]
                request.session["user_name"] = user["name"]
                request.session["user_email"] = user["email"]
                request.session["is_admin"] = bool(user["is_admin"])
                flash(request, "Login bem-sucedido!", "success")
                log_action(user["id"], "Login bem-sucedido")
                return _redirect("/dashboard")
        else:
            flash(request, "Credenciais inválidas.", "danger")
            log_action(user_id_for_log, "Tentativa de Login Falha",
                       f"Credenciais inválidas para o email: {email}")

    return render(request, "login.html")


@router.get("/logout", name="aut.logout")
async def logout(request: Request):
    request.session.clear()
    flash(request, "Logout realizado com sucesso.", "info")
    return _redirect("/login")


@router.api_route("/termos", methods=["GET", "POST"], name="aut.termos_de_uso")
async def termos_de_uso(request: Request):
    if request.session.get("terms_accepted"):
        return _redirect("/register")
    if request.method == "POST":
        form = await request.form()
        if (form.get("accept_terms") == "on" and form.get("accept_alphafold") == "on"
                and form.get("accept_detic") == "on"):
            request.session["terms_accepted"] = True
            return _redirect("/register")
        flash(request, "Você deve aceitar todos os termos para continuar.", "error")
        return _redirect("/termos")
    return render(request, "termo_de_uso.html")


@router.api_route("/register", methods=["GET", "POST"], name="aut.register")
async def register(request: Request):
    if not request.session.get("terms_accepted"):
        flash(request, "Você precisa aceitar os termos de uso antes de se registrar", "warning")
        return _redirect("/termos")

    if request.method == "POST":
        form = await request.form()
        name = form.get("name", "")
        email = form.get("email", "")
        password = form.get("password", "")
        password_confirm = form.get("password_confirm", "")

        if not validar_nome(name):
            flash(request, "Nome precisa conter nome e sobrenome.")
            return render(request, "register.html", name=name, email=email)
        if not validar_email(email):
            flash(request, "E-mail deve ser institucional válido.")
            return render(request, "register.html", name=name, email=email)
        if password != password_confirm:
            flash(request, "Senhas não conferem.")
            return render(request, "register.html", name=name, email=email)
        if not validar_senha(password):
            flash(request, "Senha deve conter mínimo 8 caracteres, letras maiúsculas, minúsculas, números e caracteres especiais.")
            return render(request, "register.html", name=name, email=email)
        if get_user_by_email(email):
            flash(request, "E-mail já cadastrado.", "danger")
            return _redirect("/login")

        user_data = {"name": name, "email": email, "password": generate_password_hash(password)}
        token = services.serializer.dumps(user_data, salt="email-verification")
        confirm_url = f"{get_setting('BASE_URL')}/confirm/{token}"
        services.send_verification_email(name, email, confirm_url)
        flash(request, "Verifique seu e-mail para confirmar o cadastro.", "info")
        log_action(None, "Novo usuário registrado", f"Email: {email}")
        return _redirect("/aviso/1")

    return render(request, "register.html")


@router.get("/confirm/{token}", name="aut.confirm_email")
async def confirm_email(request: Request, token: str):
    try:
        user_data = services.serializer.loads(token, salt="email-verification", max_age=3600)
        name, email, password = user_data["name"], user_data["email"], user_data["password"]

        if get_user_by_email(email):
            flash(request, "Este e-mail já foi confirmado anteriormente.", "info")
            return _redirect("/login")

        with session_scope() as s:
            s.add(User(name=name, email=email, password=password, is_active=0))

        log_action(None, f"Email {email} verificado com sucesso")
        services.send_admin_notification(name, email)
        flash(request, "E-mail confirmado com sucesso! Aguardando aprovação do administrador.", "success")
        return _redirect("/aviso/2")
    except Exception as e:
        flash(request, "O link de confirmação é inválido ou expirou.", "danger")
        print("Erro na confirmação:", e)
        return _redirect("/register")


@router.api_route("/esqueci_senha", methods=["GET", "POST"], name="aut.esqueci_senha")
async def esqueci_senha(request: Request):
    if request.method == "POST":
        form = await request.form()
        email = form.get("email", "")
        user = get_user_by_email(email)
        if user and user["is_active"] == 1:
            token = services.serializer.dumps(email, salt="reset-password")
            reset_url = f"{get_setting('BASE_URL')}/resetar_senha/{token}"
            services.reset_password_email(email, reset_url)
            flash(request, "Um link de redefinição foi enviado para seu e-mail.", "info")
        else:
            flash(request, "E-mail não encontrado ou inativo.", "danger")
    return render(request, "esqueci_senha.html")


@router.api_route("/resetar_senha/{token}", methods=["GET", "POST"], name="aut.resetar_senha")
async def resetar_senha(request: Request, token: str):
    try:
        email = services.serializer.loads(token, salt="reset-password", max_age=3600)
    except Exception:
        flash(request, "O link expirou ou é inválido.", "danger")
        return _redirect("/login")

    if request.method == "POST":
        form = await request.form()
        nova_senha = form.get("nova_senha", "")
        confirmar_senha = form.get("confirmar_senha", "")
        if nova_senha != confirmar_senha:
            flash(request, "As senhas não coincidem. Tente novamente.", "danger")
            return render(request, "resetar_senha.html")
        with session_scope() as s:
            s.query(User).filter(User.email == email).update(
                {User.password: generate_password_hash(nova_senha)})
        flash(request, "Senha redefinida com sucesso.", "success")
        return _redirect("/login")

    return render(request, "resetar_senha.html")


@router.api_route("/trocar_senha", methods=["GET", "POST"], name="aut.trocar_senha")
async def trocar_senha(request: Request, _=Depends(require_login)):
    if request.method == "POST":
        form = await request.form()
        senha_atual = form.get("senha_atual", "")
        nova_senha = form.get("nova_senha", "")
        confirmar = form.get("confirmar_senha", "")

        user = get_user_by_email(request.session.get("user_email"))
        if not user or not check_password_hash(user["password"], senha_atual):
            flash(request, "Senha atual incorreta.", "danger")
            log_action(request.session.get("user_id"), "Falha ao trocar senha", "Senha atual incorreta")
            return render(request, "trocar_senha.html")
        if nova_senha != confirmar:
            flash(request, "A nova senha e a confirmação não conferem.", "danger")
            return render(request, "trocar_senha.html")
        if not validar_senha(nova_senha):
            flash(request, "A senha deve ter no mínimo 8 caracteres, com maiúsculas, minúsculas, números e caracteres especiais.", "danger")
            return render(request, "trocar_senha.html")
        if check_password_hash(user["password"], nova_senha):
            flash(request, "A nova senha deve ser diferente da atual.", "warning")
            return render(request, "trocar_senha.html")

        with session_scope() as s:
            s.query(User).filter(User.id == user["id"]).update(
                {User.password: generate_password_hash(nova_senha)})
        log_action(request.session.get("user_id"), "Senha alterada com sucesso")
        flash(request, "Senha alterada com sucesso.", "success")
        return _redirect("/dashboard")

    return render(request, "trocar_senha.html")
