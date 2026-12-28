import os
import paramiko
from apps.configuration.settings_store import get_setting, get_setting_int

# Caminhos configuraveis (defaults = dentro do container).
SSH_KEY_PATH = os.getenv("ALPHAFOLD_SSH_KEY", "/home/alphaFoldWeb/.ssh/id_ed25519")
# Chave DEDICADA ao canal de controle/monitoramento (forced-command af_control).
CONTROL_KEY_PATH = os.getenv("ALPHAFOLD_SSH_CONTROL_KEY", "/home/alphaFoldWeb/.ssh/id_ed25519_monitor")
KNOWN_HOSTS_PATH = os.getenv("ALPHAFOLD_SSH_KNOWN_HOSTS", "/home/alphaFoldWeb/.ssh/known_hosts")


def _open(key_path):
    """
    Abre uma conexao SSH com o cluster usando a chave indicada e verificando
    a identidade do host (sem AutoAddPolicy -> sem MITM). Falha fechado se
    nao houver known_hosts.
    """
    host = get_setting("ALPHAFOLD_SSH_HOST")
    port = get_setting_int("ALPHAFOLD_SSH_PORT", 22)
    user = get_setting("ALPHAFOLD_SSH_USER")

    if not os.path.exists(key_path):
        raise FileNotFoundError("Chave SSH nao encontrada em: {}".format(key_path))

    if not os.path.exists(KNOWN_HOSTS_PATH):
        raise FileNotFoundError(
            "known_hosts ausente em {p}.\n"
            "Fixe a chave do host UMA vez (e confira o fingerprint antes de confiar):\n"
            "  ssh-keyscan -p {port} -t ed25519 {host} > {p}".format(
                p=KNOWN_HOSTS_PATH, port=port, host=host
            )
        )

    key = paramiko.Ed25519Key.from_private_key_file(key_path)

    ssh = paramiko.SSHClient()
    ssh.load_host_keys(KNOWN_HOSTS_PATH)
    ssh.set_missing_host_key_policy(paramiko.RejectPolicy())  # fail-closed

    ssh.connect(
        hostname=host,
        port=port,
        username=user,
        pkey=key,
        allow_agent=False,
        look_for_keys=False,
        timeout=15,
    )
    return ssh


def get_ssh_connection():
    """Conexao de SUBMISSAO (chave com acesso a sftp/sbatch)."""
    return _open(SSH_KEY_PATH)


def get_control_connection():
    """
    Conexao de CONTROLE/MONITORAMENTO, presa ao forced-command af_control no
    cluster. A chave so consegue rodar queue/status/cancel/priority -- nunca
    shell. Use para o polling de 30s e para cancelar/priorizar.
    """
    return _open(CONTROL_KEY_PATH)
