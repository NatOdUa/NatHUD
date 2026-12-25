"""Local rotating diagnostic log; never log raw URLs, credentials or payloads."""
import logging
import threading
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path

_lock = threading.RLock()

class _ProfileFileHandler(RotatingFileHandler):
    """A retired handler must never reopen the file after shutdown."""
    def emit(self, record):
        if not self._closed:
            super().emit(record)


class _ProfileNullHandler(logging.NullHandler):
    pass


def configure_logging(config_path):
    log = logging.getLogger('NatHUD')
    with _lock:
        if any(isinstance(h, (_ProfileFileHandler, _ProfileNullHandler)) for h in log.handlers):
            return log
        log.setLevel(logging.INFO)
        log.propagate = False
        try:
            path = Path(config_path).resolve().parent/'logs'/'nathud.log'
            path.parent.mkdir(parents=True, exist_ok=True)
            handler = _ProfileFileHandler(path, maxBytes=1024*1024, backupCount=3, encoding='utf-8')
            handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(threadName)s %(message)s'))
            log.addHandler(handler)
        except OSError:
            log.addHandler(_ProfileNullHandler())
        return log


def close_logging():
    """Release the owned file handle, even if a worker holds an old reference.

    Do not close unrelated handlers or mutate the root logger.
    """
    log = logging.getLogger('NatHUD')
    with _lock:
        for handler in tuple(log.handlers):
            if isinstance(handler, (_ProfileFileHandler, _ProfileNullHandler)):
                log.removeHandler(handler)
                handler.close()


def safe_failure(component, exc):
    frames = ' > '.join(f'{Path(f.filename).name}:{f.lineno}:{f.name}' for f in traceback.extract_tb(exc.__traceback__, limit=8))
    logging.getLogger('NatHUD').warning('%s failed: %s [%s]', component, type(exc).__name__, frames)
