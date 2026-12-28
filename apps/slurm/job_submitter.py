"""
Submissao de jobs AlphaFold ao Slurm.

Regra de ouro (pos-incidente 2026-12): o app NUNCA recebe nem executa um
comando livre. Este modulo recebe apenas identificadores ja validados e
monta o comando Docker internamente, com todos os caminhos citados por
shlex.quote. O script e gravado via SFTP (sem echo/base64/heredoc).
Ver apps/slurm/validation.py.
"""
import uuid
import shlex
import posixpath

from conections import get_ssh_connection
from apps.configuration.settings_store import get_setting
from .validation import safe_component, sanitize_username, validate_resources


def _exec(ssh, command):
    """Executa um comando remoto e retorna (exit_code, stdout, stderr)."""
    stdin, stdout, stderr = ssh.exec_command(command)
    exit_code = stdout.channel.recv_exit_status()
    out = stdout.read().decode(errors="ignore").strip()
    err = stderr.read().decode(errors="ignore").strip()
    return exit_code, out, err


def _docker_command(user_clean, base_name, safe_filename):
    """Monta o `docker run` do AlphaFold3 com os caminhos de host citados."""
    input_dir = posixpath.join(get_setting("ALPHAFOLD_INPUT_BASE"), user_clean)
    output_user = posixpath.join(get_setting("ALPHAFOLD_OUTPUT_BASE"), user_clean)
    return " ".join([
        "docker run --rm",
        "--volume {}:/root/af_input".format(shlex.quote(input_dir)),
        "--volume {}:/root/af_output".format(shlex.quote(output_user)),
        "--volume {}:/root/models".format(shlex.quote(get_setting("ALPHAFOLD_PARAMS"))),
        "--volume {}:/root/public_databases".format(shlex.quote(get_setting("ALPHAFOLD_DB"))),
        "--gpus all alphafold3",
        "python run_alphafold.py",
        # base_name e safe_filename ja validados por safe_component (sem metacaracteres).
        "--json_path=/root/af_input/{}".format(safe_filename),
        "--output_dir=/root/af_output/{}".format(base_name),
    ])


def _sbatch_script(job_name, docker_cmd, gpu, cpus, mem, time, sbatch_dir):
    out = posixpath.join(sbatch_dir, job_name + ".out")
    err = posixpath.join(sbatch_dir, job_name + ".err")
    return (
        "#!/bin/bash\n"
        "#SBATCH --job-name={job_name}\n"
        "#SBATCH --output={out}\n"
        "#SBATCH --error={err}\n"
        "#SBATCH --gres=gpu:{gpu}\n"
        "#SBATCH -p all\n"
        "#SBATCH --ntasks=1\n"
        "#SBATCH --cpus-per-task={cpus}\n"
        "#SBATCH --mem={mem}\n"
        "#SBATCH -t {time}\n"
        "\n"
        'echo "Job iniciado em $(date)"\n'
        'echo "Node: $SLURMD_NODENAME"\n'
        "\n"
        "{docker_cmd}\n"
        "\n"
        'echo "Job finalizado em $(date)"\n'
    ).format(
        job_name=job_name, out=out, err=err, gpu=gpu, cpus=cpus,
        mem=mem, time=time, docker_cmd=docker_cmd,
    )


def submit_slurm_job(user, filename, base_name, gpu=1, cpus=8, mem="32G", time="24:00:00"):
    """
    Submete um job AlphaFold ao Slurm.

    `user`, `filename` e `base_name` DEVEM ser os valores ja validados pela view
    (sanitize_username / make_job_names). Revalidamos aqui como defesa em
    profundidade. Retorna o job_id do Slurm (str).
    """
    user_clean = sanitize_username(user)
    base_name = safe_component(base_name, "base_name")
    safe_filename = safe_component(filename, "filename")
    gpu, cpus, mem, time = validate_resources(gpu, cpus, mem, time)

    job_uid = uuid.uuid4().hex[:8]
    job_name = "af_{}_{}".format(base_name, job_uid)

    output_user = posixpath.join(get_setting("ALPHAFOLD_OUTPUT_BASE"), user_clean)
    sbatch_dir = posixpath.join(output_user, "_slurm")

    docker_cmd = _docker_command(user_clean, base_name, safe_filename)
    script = _sbatch_script(job_name, docker_cmd, gpu, cpus, mem, time, sbatch_dir)
    script_path = posixpath.join(sbatch_dir, job_name + ".sh")

    ssh = get_ssh_connection()
    try:
        # Diretorio de scripts POR USUARIO (nunca /tmp compartilhado e world-writable).
        code, _out, err = _exec(ssh, "mkdir -p {}".format(shlex.quote(sbatch_dir)))
        if code != 0:
            raise RuntimeError("Erro criando diretorio de scripts: " + err)

        # Grava o script via SFTP: sem shell, sem echo/base64/heredoc.
        sftp = ssh.open_sftp()
        with sftp.file(script_path, "w") as fh:
            fh.write(script)
        sftp.chmod(script_path, 0o700)
        sftp.close()

        # Submete com o caminho citado.
        code, out, err = _exec(ssh, "sbatch {}".format(shlex.quote(script_path)))
        if code != 0:
            raise RuntimeError("Erro submetendo job: " + err)

        parts = out.split()
        if not parts:
            raise RuntimeError("Nao foi possivel extrair o job_id. Saida: " + out)
        return parts[-1]
    finally:
        ssh.close()
