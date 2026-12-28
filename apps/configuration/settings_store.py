"""
Configuracoes operacionais persistidas no BANCO (tabela `config`), com
resolucao em runtime: valor do banco -> fallback para variavel de ambiente/.env.

SEGREDOS NAO ficam aqui (SECRET_KEY, EMAIL_PASSWORD, MYSQL_*, chaves SSH):
continuam so no .env e nunca sao expostos/editaveis pela web.

Uso:
    from apps.configuration.settings_store import get_setting
    host = get_setting('ALPHAFOLD_SSH_HOST')
"""
import os
import time

from db import session_scope
from models import Config

# Whitelist do que pode ser editado pela tela de configuracao (nao-segredo).
# ordem = ordem de exibicao. 'type' so afeta o input do form.
SETTINGS_SPEC = [
    ("ALPHAFOLD_SSH_HOST",   {"label": "Servidor SSH (host)",        "help": "Endereço do servidor de processamento.", "type": "text"}),
    ("ALPHAFOLD_SSH_PORT",   {"label": "Porta SSH",                  "help": "Porta SSH do servidor (padrão 22).",     "type": "number"}),
    ("ALPHAFOLD_SSH_USER",   {"label": "Usuário SSH",                "help": "Usuário usado na conexão com o servidor.", "type": "text"}),
    ("ALPHAFOLD_INPUT_BASE", {"label": "Diretório base de entrada",  "help": "Base no servidor para arquivos de entrada.", "type": "text"}),
    ("ALPHAFOLD_OUTPUT_BASE",{"label": "Diretório base de saída",    "help": "Base no servidor para arquivos de saída.",  "type": "text"}),
    ("ALPHAFOLD_PARAMS",     {"label": "Parâmetros/modelos",         "help": "Caminho dos parâmetros e modelos do AlphaFold.", "type": "text"}),
    ("ALPHAFOLD_DB",         {"label": "Bancos de dados AlphaFold",  "help": "Caminho dos bancos de dados do AlphaFold.", "type": "text"}),
    ("ALPHAFOLD_PREDICTION", {"label": "Subpasta de predições",      "help": "Subdiretório onde ficam as predições.",     "type": "text"}),
    ("EMAIL_SENDER",         {"label": "E-mail remetente",           "help": "Endereço usado para enviar notificações.",  "type": "text"}),
    ("BASE_URL",             {"label": "URL base da aplicação",      "help": "Usada em links de e-mails (ex.: https://alphafold.cqmed...).", "type": "text"}),
]

EDITABLE_KEYS = [k for k, _ in SETTINGS_SPEC]

# Cache curto em memoria para nao bater no banco a cada chamada (SSH/paths sao
# usados em loops). Invalida no set_setting() e expira sozinho.
_CACHE = {}
_CACHE_TS = 0.0
_CACHE_TTL = 5.0  # segundos


def _load_all_from_db():
    with session_scope() as s:
        return {c.key: c.value for c in s.query(Config).all()}


def _refresh_cache():
    global _CACHE, _CACHE_TS
    try:
        _CACHE = _load_all_from_db()
    except Exception as e:
        # Se o banco estiver indisponivel, nao derruba o app: usa so o .env.
        print(f"[settings] Falha ao ler config do banco (usando .env): {e}")
        _CACHE = {}
    _CACHE_TS = time.time()


def get_setting(key, default=None):
    """Valor do banco (se houver) senao da variavel de ambiente/.env senao default."""
    global _CACHE_TS
    if time.time() - _CACHE_TS > _CACHE_TTL:
        _refresh_cache()
    val = _CACHE.get(key)
    if val is not None and val != "":
        return val
    env_val = os.getenv(key)
    if env_val is not None and env_val != "":
        return env_val
    return default


def get_setting_int(key, default=0):
    try:
        return int(get_setting(key, default))
    except (TypeError, ValueError):
        return default


def set_setting(key, value):
    """Grava/atualiza uma chave no banco (upsert) e invalida o cache."""
    global _CACHE_TS
    with session_scope() as s:
        row = s.query(Config).filter(Config.key == key).first()
        if row is None:
            s.add(Config(key=key, value=value))
        else:
            row.value = value
    _CACHE_TS = 0.0  # forca refresh na proxima leitura


def get_effective_settings():
    """Para a tela: lista (key, spec, valor_efetivo, origem) das chaves editaveis."""
    db_vals = {}
    try:
        db_vals = _load_all_from_db()
    except Exception:
        db_vals = {}
    out = []
    for key, spec in SETTINGS_SPEC:
        if db_vals.get(key) not in (None, ""):
            value, origem = db_vals[key], "banco"
        else:
            env_val = os.getenv(key)
            value, origem = (env_val if env_val not in (None, "") else ""), ("arquivo .env" if env_val else "não definido")
        out.append((key, spec, value, origem))
    return out
