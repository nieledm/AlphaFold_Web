#!/usr/bin/env bash
# =====================================================================
# af_control.sh  --  forced-command para a chave de MONITORAMENTO do app web
# ---------------------------------------------------------------------
# A chave que usa este wrapper NAO consegue abrir shell: so os verbos
# abaixo, com argumentos estritamente validados. Mesmo roubada, ela nao
# serve para RCE.
#
# INSTALACAO (no cluster, como o usuario de servico, p.ex. alphaFoldWeb):
#   1) Copie para um lugar que o usuario NAO possa editar (root):
#        sudo install -m 0755 -o root -g root af_control.sh /usr/local/bin/af_control.sh
#   2) Gere uma chave DEDICADA so para monitoramento (separada da de submissao):
#        ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519_monitor -N ''
#   3) No ~/.ssh/authorized_keys do cluster, prefixe a chave publica com:
#        command="/usr/local/bin/af_control.sh",restrict,no-pty ssh-ed25519 AAAA... web-monitor
#      ("restrict" ja desliga port/agent/x11-forwarding e pty.)
#   4) No app, use essa chave para monitorar/cancelar:  ssh af-monitor queue
# =====================================================================
set -euo pipefail

cmd="${SSH_ORIGINAL_COMMAND:-}"
# Primeira palavra = verbo; segunda = argumento (se houver).
verb="${cmd%% *}"
arg1="$(awk '{print $2}' <<<"$cmd")"

is_jobid() { [[ "${1:-}" =~ ^[0-9]+$ ]]; }

case "$verb" in
  queue)
    exec squeue -o '%i|%u|%j|%T|%b|%C|%m|%L|%P' --noheader
    ;;
  status)
    is_jobid "$arg1" || { echo "job_id invalido" >&2; exit 2; }
    # Job ativo? squeue (nao depende de accounting). Senao, historico via sacct.
    s="$(squeue -j "$arg1" -o '%T' --noheader 2>/dev/null || true)"
    if [[ -n "$s" ]]; then
      printf '%s\n' "$s"
      exit 0
    fi
    exec sacct -j "$arg1" --format=State --noheader --parsable2
    ;;
  cancel)
    is_jobid "$arg1" || { echo "job_id invalido" >&2; exit 2; }
    exec scancel "$arg1"
    ;;
  priority)
    # Opcional (requer que o usuario tenha permissao no Slurm): ajusta a nice.
    # uso: priority <jobid> <nice_positivo_ou_negativo>
    arg2="$(awk '{print $3}' <<<"$cmd")"
    is_jobid "$arg1" || { echo "job_id invalido" >&2; exit 2; }
    [[ "${arg2:-}" =~ ^-?[0-9]{1,6}$ ]] || { echo "nice invalido" >&2; exit 2; }
    exec scontrol update jobid="$arg1" nice="$arg2"
    ;;
  *)
    echo "Comando nao permitido" >&2
    exit 1
    ;;
esac
