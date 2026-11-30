"""Logs em arquivo com rotação. Tokens e URLs de pareamento nunca vão para o log."""
import logging
import re
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

_TOKEN_IN_TEXT = re.compile(r"(token|t)=[^&\s\"']+", re.IGNORECASE)


class RedactFilter(logging.Filter):
    """Remove segredos conhecidos e parâmetros token=/t= de qualquer mensagem."""

    def __init__(self):
        super().__init__()
        self._secrets: set[str] = set()

    def add_secret(self, value: str) -> None:
        if value and len(value) >= 8:
            self._secrets.add(value)

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        for secret in self._secrets:
            msg = msg.replace(secret, "***")
        record.msg, record.args = _TOKEN_IN_TEXT.sub(r"\1=***", msg), None
        return True


redactor = RedactFilter()


def setup_logging(logs_dir: Path, console: bool = False, level: int = logging.INFO) -> Path:
    logs_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(level)
    for h in list(root.handlers):
        if getattr(h, "_phone_remote", False):
            root.removeHandler(h)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    log_file = logs_dir / "phone-remote.log"
    handlers: list[logging.Handler] = [
        RotatingFileHandler(log_file, maxBytes=512_000, backupCount=3, encoding="utf-8")]
    if console and sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    for h in handlers:
        h.setFormatter(fmt)
        h.addFilter(redactor)
        h._phone_remote = True
        root.addHandler(h)
    return log_file
