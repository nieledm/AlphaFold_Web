from datetime import datetime
import pytz

from db import session_scope
from models import Log


def log_action(user_id, action, details=None):
    """Registra uma ação na tabela de logs (ORM)."""
    tz = pytz.timezone('America/Sao_Paulo')
    timestamp = datetime.now(tz).strftime('%Y-%m-%d %H:%M:%S')
    try:
        with session_scope() as s:
            s.add(Log(user_id=user_id, action=action,
                      timestamp=timestamp, details=details))
    except Exception as e:
        # log nunca deve derrubar a requisicao principal
        print(f"[log_action] Falha ao registrar log: {e}")
