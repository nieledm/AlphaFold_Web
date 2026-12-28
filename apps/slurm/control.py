"""
Cliente do canal de CONTROLE/MONITORAMENTO do Slurm (SSH blindado).

Fala com o cluster atraves da chave presa ao forced-command `af_control`
(ver cluster/af_control.sh). O verbo enviado vira SSH_ORIGINAL_COMMAND no
servidor, que so aceita: queue | status <id> | cancel <id> | priority <id> <nice>.
Mesmo que a chave vaze, nao ha shell. Todo job_id e validado aqui tambem.
"""
from conections import get_control_connection


def _run(verb):
    ssh = get_control_connection()
    try:
        stdin, stdout, stderr = ssh.exec_command(verb)
        code = stdout.channel.recv_exit_status()
        out = stdout.read().decode(errors="ignore")
        err = stderr.read().decode(errors="ignore")
        return code, out, err
    finally:
        ssh.close()


def _jobid(job_id):
    s = str(job_id).strip()
    if not s.isdigit():
        raise ValueError("job_id invalido: {!r}".format(job_id))
    return s


def af_queue():
    """Retorna o texto bruto da fila (formato %i|%u|%j|%T|%b|%C|%m|%L|%P)."""
    code, out, err = _run("queue")
    if code != 0:
        raise RuntimeError("queue falhou: " + err.strip())
    return out


def af_status(job_id):
    """Retorna (exit_code, stdout, stderr) do status do job."""
    return _run("status " + _jobid(job_id))


def af_cancel(job_id):
    """Cancela o job. Retorna (ok: bool, mensagem: str)."""
    code, out, err = _run("cancel " + _jobid(job_id))
    return code == 0, (out or err).strip()


def af_priority(job_id, nice):
    """Ajusta a nice do job no Slurm (nice menor = mais prioridade)."""
    nice = int(nice)
    code, out, err = _run("priority {} {}".format(_jobid(job_id), nice))
    return code == 0, (out or err).strip()
