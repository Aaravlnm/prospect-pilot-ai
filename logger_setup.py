"""
Centralised logging configuration.

Every module imports `get_logger(__name__)` to get a child logger that
writes to both the console and a rotating log file.
"""

import logging
import sys
from logging.handlers import RotatingFileHandler
from config import LOG_DIR


_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)-25s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
_LOG_FILE = LOG_DIR / "outreach_agent.log"
_MAX_BYTES = 5 * 1024 * 1024  # 5 MB per file
_BACKUP_COUNT = 3

# Configure root logger once
_root = logging.getLogger("outreach")
_root.setLevel(logging.DEBUG)

if not _root.handlers:
    # Console handler — INFO and above
    _console = logging.StreamHandler(sys.stdout)
    _console.setLevel(logging.INFO)
    _console.setFormatter(logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT))
    _root.addHandler(_console)

    # File handler — DEBUG and above, rotating
    _file = RotatingFileHandler(
        _LOG_FILE, maxBytes=_MAX_BYTES, backupCount=_BACKUP_COUNT
    )
    _file.setLevel(logging.DEBUG)
    _file.setFormatter(logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT))
    _root.addHandler(_file)


def get_logger(name: str) -> logging.Logger:
    """Return a child logger under the 'outreach' namespace."""
    return _root.getChild(name)
