"""
Validacao e sanitizacao de entrada para submissao de jobs AlphaFold.

Centraliza TODAS as regras para que nenhum valor controlado pelo usuario
(nome de arquivo, usuario, recursos, JSON) chegue a uma shell ou a um
caminho sem passar por aqui. Pos-incidente 2026-12 (RCE via /slurm).
"""
import json
import re
import uuid

# Componentes de caminho/arquivo: alfanumerico, ponto, hifen, underscore.
_SAFE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9._-]+")
_MEM_RE = re.compile(r"^[0-9]{1,5}[MG]$")
_TIME_RE = re.compile(r"^[0-9]{1,3}:[0-5][0-9]:[0-5][0-9]$")

MAX_JSON_BYTES = 2 * 1024 * 1024  # 2 MB


def safe_component(value, field="valor"):
    """Garante que `value` e um componente de caminho seguro, ou levanta ValueError."""
    if not isinstance(value, str):
        raise ValueError("{} invalido (tipo inesperado).".format(field))
    value = value.strip()
    if ".." in value or "/" in value or "\\" in value:
        raise ValueError("{} contem caracteres de caminho proibidos.".format(field))
    if not _SAFE_RE.match(value):
        raise ValueError("{} fora do padrao permitido [A-Za-z0-9._-].".format(field))
    return value


def sanitize_username(name):
    """Deriva um nome de usuario seguro para uso em caminhos."""
    if not isinstance(name, str):
        raise ValueError("Usuario invalido.")
    cleaned = _UNSAFE_CHARS.sub("_", name.strip().replace(" ", ""))
    cleaned = cleaned.strip("._-")[:64]
    if not cleaned:
        raise ValueError("Usuario resultou vazio apos sanitizacao.")
    return cleaned


def make_job_names(original_filename):
    """
    A partir do nome enviado pelo usuario (NAO confiavel), gera um base_name
    seguro e unico e o nome de arquivo correspondente.
    Retorna (base_name, filename).
    """
    stem = ""
    if isinstance(original_filename, str):
        stem = original_filename.rsplit(".", 1)[0]
    stem = _UNSAFE_CHARS.sub("_", stem).strip("._-")[:40]
    if not stem:
        stem = "job"
    base_name = "{}_{}".format(stem, uuid.uuid4().hex[:6])
    return base_name, base_name + ".json"


def validate_af_json(text):
    """
    Valida tamanho e estrutura minima do JSON de entrada do AlphaFold3.
    Retorna o JSON re-serializado (normalizado). Levanta ValueError se invalido.
    """
    if not isinstance(text, str):
        raise ValueError("Conteudo ausente.")
    if len(text.encode("utf-8")) > MAX_JSON_BYTES:
        raise ValueError("Arquivo maior que o limite de 2 MB.")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError("JSON malformado: {}".format(e))
    if not isinstance(data, dict):
        raise ValueError("O JSON de entrada deve ser um objeto.")
    if "sequences" in data and not isinstance(data["sequences"], list):
        raise ValueError("'sequences' deve ser uma lista.")
    return json.dumps(data, ensure_ascii=False)


def validate_resources(gpu=1, cpus=8, mem="32G", time="24:00:00"):
    """Valida os recursos do Slurm. Retorna (gpu:int, cpus:int, mem:str, time:str)."""
    try:
        gpu = int(gpu)
        cpus = int(cpus)
    except (TypeError, ValueError):
        raise ValueError("gpu e cpus devem ser inteiros.")
    if not (0 <= gpu <= 8):
        raise ValueError("gpu fora do intervalo permitido (0-8).")
    if not (1 <= cpus <= 64):
        raise ValueError("cpus fora do intervalo permitido (1-64).")
    mem = str(mem).strip().upper()
    if not _MEM_RE.match(mem):
        raise ValueError("mem invalida (use p.ex. 32G ou 512M).")
    time = str(time).strip()
    if not _TIME_RE.match(time):
        raise ValueError("time invalido (use HH:MM:SS).")
    return gpu, cpus, mem, time
