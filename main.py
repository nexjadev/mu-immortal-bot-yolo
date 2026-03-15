"""
main.py — Punto de entrada del bot de automatizacion.

Responsabilidad unica: inicializar la infraestructura transversal (logging,
configuracion, manejo de senales) y lanzar BotCore. No contiene logica de
negocio ni acceso a hardware.
"""

import json
import logging
import signal
import sys
from pathlib import Path

from src.engine.bot_core import BotCore
from utils.kill_switch import from_config as kill_switch_from_config
from utils.logger import setup_logger as _setup_logger

# Directorio raiz del proyecto (donde vive este archivo)
_PROJECT_ROOT = Path(__file__).resolve().parent
_CONFIG_PATH = _PROJECT_ROOT / "config.json"

def setup_logger(log_dir: str = "logs", level: str = "INFO") -> None:
    """Delega en utils.logger.setup_logger (con rotación de archivos)."""
    _setup_logger(log_dir=_PROJECT_ROOT / log_dir, level=level)


def load_config() -> dict:
    """Lee y retorna el contenido de config.json desde la raiz del proyecto.

    Returns:
        Diccionario con la configuracion completa del proyecto.

    Raises:
        FileNotFoundError: Si config.json no existe en la raiz del proyecto.
        json.JSONDecodeError: Si el archivo no es JSON valido.
    """
    if not _CONFIG_PATH.exists():
        raise FileNotFoundError(
            f"Archivo de configuracion no encontrado: {_CONFIG_PATH}\n"
            "Asegurate de ejecutar main.py desde la raiz del proyecto y de que "
            "config.json exista."
        )

    with open(_CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


if __name__ == "__main__":
    # 1. Inicializar logging (con defaults; se sobreescribe tras leer config)
    setup_logger()

    logger = logging.getLogger(__name__)

    # 2. Cargar configuracion
    try:
        cfg = load_config()
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        logging.critical("Error cargando configuracion: %s", exc)
        sys.exit(1)

    # Ajustar nivel de log segun config si esta definido
    log_cfg = cfg.get("logging", {})
    log_level = log_cfg.get("level", "INFO")
    log_dir = log_cfg.get("log_dir", "logs")

    # Reinicializar con valores definitivos del config
    for handler in logging.getLogger().handlers[:]:
        logging.getLogger().removeHandler(handler)
    setup_logger(log_dir=log_dir, level=log_level)
    logger = logging.getLogger(__name__)

    # 3. Instanciar BotCore
    bot = BotCore(cfg)

    # 4. Kill-switch físico (tecla F10 por defecto, configurable en config.json)
    ks = kill_switch_from_config(callback=bot.stop, config=cfg)
    ks.start()

    # 5. Registrar handler para SIGINT (Ctrl+C)
    def _handle_sigint(signum: int, frame: object) -> None:  # noqa: ARG001
        logger.info("SIGINT recibido — deteniendo BotCore...")
        bot.stop()
        ks.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, _handle_sigint)

    # 6. Arrancar el bucle principal
    logger.info("Iniciando BotCore...")
    try:
        bot.run()
    except Exception as exc:  # noqa: BLE001
        logger.critical("Error fatal en BotCore: %s", exc, exc_info=True)
        sys.exit(1)
