"""
kill_switch.py — Kill-switch físico por teclado para detención de emergencia.

Escucha una tecla maestra en un hilo de fondo. Al detectarla, llama al
callback registrado (bot.stop()) y termina el proceso limpiamente.
No depende de cv2.waitKey: funciona aunque la ventana de OpenCV no tenga foco.

Requiere: pip install keyboard
"""

import logging
import sys
import threading
from typing import Callable

logger = logging.getLogger(__name__)

# Tecla maestra por defecto. Puede sobreescribirse desde config.json.
_DEFAULT_KEY = "F10"


class KillSwitch:
    """Escucha una tecla maestra en un hilo daemon y ejecuta un callback al activarse.

    Uso:
        ks = KillSwitch(callback=bot.stop)
        ks.start()
        # ...bot corriendo...
        ks.stop()  # limpieza manual si el bot termina por otra vía

    Args:
        callback: Función a llamar cuando se presione la tecla maestra.
                  Debe ser thread-safe (se ejecuta en el hilo de escucha).
        key:      Nombre de la tecla a escuchar (formato `keyboard` lib).
                  Ejemplos: "F10", "end", "ctrl+shift+k".
        exit_process: Si True, llama a sys.exit(0) después del callback.
    """

    def __init__(
        self,
        callback: Callable[[], None],
        key: str = _DEFAULT_KEY,
        exit_process: bool = True,
    ) -> None:
        self._callback = callback
        self._key = key
        self._exit_process = exit_process
        self._thread: threading.Thread | None = None
        self._active = False

    def start(self) -> None:
        """Inicia el hilo de escucha en segundo plano."""
        try:
            import keyboard  # importación diferida — no falla si no está instalado al importar el módulo
        except ImportError:
            logger.warning(
                "Kill-switch desactivado: 'keyboard' no está instalado. "
                "Ejecuta: pip install keyboard"
            )
            return

        self._active = True
        self._thread = threading.Thread(target=self._listen, daemon=True)
        self._thread.start()
        logger.info("Kill-switch activo — tecla maestra: %s", self._key)

    def stop(self) -> None:
        """Detiene el hilo de escucha (limpieza cuando el bot cierra normalmente)."""
        self._active = False
        # El hilo es daemon; terminará junto al proceso si no se une explícitamente.

    def _listen(self) -> None:
        """Loop de escucha en hilo de fondo. Bloquea hasta detectar la tecla."""
        try:
            import keyboard

            keyboard.wait(self._key)

            if not self._active:
                return  # ya fue detenido manualmente

            logger.critical(
                "KILL-SWITCH ACTIVADO (%s) — deteniendo bot inmediatamente", self._key
            )
            try:
                self._callback()
            except Exception as exc:
                logger.error("Error en callback del kill-switch: %s", exc)

            if self._exit_process:
                sys.exit(0)

        except Exception as exc:
            logger.error("Error en hilo kill-switch: %s", exc)


def from_config(callback: Callable[[], None], config: dict) -> "KillSwitch":
    """Factoría que lee la tecla maestra desde config.json.

    Lee config["kill_switch"]["key"] con fallback a _DEFAULT_KEY.

    Args:
        callback: Función a llamar al activar el kill-switch.
        config:   Diccionario cargado desde config.json.

    Returns:
        Instancia de KillSwitch lista para llamar .start().
    """
    key = config.get("kill_switch", {}).get("key", _DEFAULT_KEY)
    return KillSwitch(callback=callback, key=key)
