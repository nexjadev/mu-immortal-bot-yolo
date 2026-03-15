"""
logger.py — Configuración centralizada del sistema de logging.

Provee un setup con rotación de archivos para evitar que bot.log crezca
indefinidamente en sesiones largas. main.py puede importar setup_logger
desde aquí en lugar de definirlo inline.
"""

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# Tamaño máximo por archivo de log antes de rotar (5 MB).
_MAX_BYTES = 5 * 1024 * 1024

# Número de backups a conservar (bot.log.1, bot.log.2, ...).
_BACKUP_COUNT = 3


def setup_logger(
    log_dir: str | Path = "logs",
    level: str = "INFO",
    log_filename: str = "bot.log",
) -> None:
    """Configura el logger raíz con salida a consola y archivo rotativo.

    Idempotente: si ya hay handlers registrados los reemplaza para evitar
    duplicados al llamarse más de una vez (ej. al releer config).

    Args:
        log_dir:      Directorio donde se escribirá el archivo de log.
        level:        Nivel de logging como string (DEBUG, INFO, WARNING, ERROR).
        log_filename: Nombre del archivo de log (default: bot.log).
    """
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    numeric_level = getattr(logging, level.upper(), logging.INFO)
    formatter = logging.Formatter(_FORMAT, datefmt=_DATE_FORMAT)

    # Consola
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    console_handler.setLevel(numeric_level)

    # Archivo con rotación
    file_handler = RotatingFileHandler(
        log_path / log_filename,
        maxBytes=_MAX_BYTES,
        backupCount=_BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    file_handler.setLevel(numeric_level)

    root = logging.getLogger()
    # Limpiar handlers previos para evitar duplicados
    for h in root.handlers[:]:
        root.removeHandler(h)

    root.setLevel(numeric_level)
    root.addHandler(console_handler)
    root.addHandler(file_handler)


def get_logger(name: str) -> logging.Logger:
    """Shortcut para obtener un logger nombrado.

    Args:
        name: Nombre del logger, convencionalmente __name__ del módulo llamante.

    Returns:
        Logger configurado listo para usar.
    """
    return logging.getLogger(name)
