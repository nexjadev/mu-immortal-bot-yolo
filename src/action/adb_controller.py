"""
adb_controller.py — Interfaz de alto nivel sobre ADB con humanización de entradas.

Encapsula todos los comandos ADB del proyecto. Cada interacción aplica
varianza de coordenadas y temporizado no determinístico mediante el módulo
humanizer, para dificultar la detección por sistemas Anti-Cheat.
"""

import json
import logging
import subprocess
import time
from pathlib import Path

from . import humanizer

logger = logging.getLogger(__name__)

# Ruta canónica al config.json desde la raíz del proyecto
_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config.json"


def _load_adb_serial_from_config() -> str | None:
    """Lee el serial ADB del dispositivo desde config.json.

    Returns:
        El valor de config["adb"]["device_serial"], o None si la clave
        no existe o el fichero no puede leerse.
    """
    try:
        with open(_CONFIG_PATH, encoding="utf-8") as f:
            cfg = json.load(f)
        return cfg.get("adb", {}).get("device_serial", None)
    except (FileNotFoundError, json.JSONDecodeError, OSError) as exc:
        logger.warning("No se pudo leer device_serial desde config.json: %s", exc)
        return None


class ADBController:
    """Controlador ADB con humanización de coordenadas y duraciones.

    Todos los métodos de interacción con la pantalla aplican ruido gaussiano
    sobre coordenadas y jitter sobre duraciones para imitar gestos humanos.
    """

    def __init__(self, device_serial: str | None = None) -> None:
        """Inicializa el controlador ADB.

        Args:
            device_serial: Serial del dispositivo Android objetivo.
                Si es None, intenta leerlo desde config.json["adb"]["device_serial"].
                Si tampoco está en config, usa el único dispositivo conectado.

        Raises:
            EnvironmentError: Si ADB no está disponible en el PATH del sistema.
        """
        serial = device_serial if device_serial is not None else _load_adb_serial_from_config()

        if serial:
            self._prefix = ["adb", "-s", serial]
            logger.info("ADBController inicializado para dispositivo: %s", serial)
        else:
            self._prefix = ["adb"]
            logger.info("ADBController inicializado (primer dispositivo disponible)")

        # Verificar que ADB esté disponible
        try:
            result = subprocess.run(
                ["adb", "version"],
                check=True,
                capture_output=True,
                text=True,
            )
            logger.debug("ADB disponible: %s", result.stdout.splitlines()[0])
        except (subprocess.CalledProcessError, FileNotFoundError) as exc:
            raise EnvironmentError(
                "ADB no está disponible en el PATH del sistema. "
                "Instala Android platform-tools y asegúrate de que 'adb' sea ejecutable."
            ) from exc

    # ------------------------------------------------------------------
    # Métodos públicos de interacción
    # ------------------------------------------------------------------

    def human_tap(self, x: int, y: int) -> None:
        """Realiza un toque humanizado en las coordenadas (x, y).

        Aplica jitter gaussiano sobre la posición y una duración variable
        entre 1–2 ms. Usa `input swipe` en lugar de `input tap` para
        controlar la duración del contacto y evadir heurísticas de Anti-Cheat.

        Args:
            x: Coordenada horizontal del punto objetivo.
            y: Coordenada vertical del punto objetivo.
        """
        fx, fy = humanizer.humanize_point(x, y)
        duration_ms = humanizer.humanize_duration(base_ms=1, jitter_ms=1)

        cmd = f"shell input swipe {fx} {fy} {fx} {fy} {duration_ms}"
        logger.debug("human_tap: objetivo=(%d,%d) final=(%d,%d) dur=%dms", x, y, fx, fy, duration_ms)

        try:
            subprocess.run(self._prefix + cmd.split(), check=True, capture_output=True)
        except subprocess.CalledProcessError as exc:
            logger.error(
                "Error en human_tap(%d,%d): %s — stderr: %s",
                x, y, exc, exc.stderr.decode(errors="replace").strip(),
            )

        time.sleep(humanizer.random_micro_pause())

    def swipe(
        self,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        duration_ms: int = 300,
    ) -> None:
        """Realiza un swipe humanizado desde (x1, y1) hasta (x2, y2).

        Humaniza de forma independiente el punto de inicio y el de fin
        para que cada gesto tenga una trayectoria ligeramente distinta.

        Args:
            x1: Columna del punto de inicio.
            y1: Fila del punto de inicio.
            x2: Columna del punto de fin.
            y2: Fila del punto de fin.
            duration_ms: Duración base del swipe en ms (default 300).
                         Se le aplica un jitter de ±20 ms.
        """
        sx, sy = humanizer.humanize_point(x1, y1)
        ex, ey = humanizer.humanize_point(x2, y2)
        final_dur = humanizer.humanize_duration(base_ms=duration_ms, jitter_ms=20)

        cmd = f"shell input swipe {sx} {sy} {ex} {ey} {final_dur}"
        logger.debug(
            "swipe: inicio=(%d,%d)->(%d,%d) fin=(%d,%d)->(%d,%d) dur=%dms",
            x1, y1, sx, sy, x2, y2, ex, ey, final_dur,
        )

        try:
            subprocess.run(self._prefix + cmd.split(), check=True, capture_output=True)
        except subprocess.CalledProcessError as exc:
            logger.error(
                "Error en swipe(%d,%d)->(%d,%d): %s — stderr: %s",
                x1, y1, x2, y2, exc, exc.stderr.decode(errors="replace").strip(),
            )

        time.sleep(humanizer.random_micro_pause())

    def tap(self, x: int, y: int) -> None:
        """Alias semántico de human_tap para compatibilidad con código externo.

        Args:
            x: Coordenada horizontal del punto objetivo.
            y: Coordenada vertical del punto objetivo.
        """
        self.human_tap(x, y)

    def is_connected(self) -> bool:
        """Comprueba si hay al menos un dispositivo Android conectado.

        Ejecuta `adb devices` y analiza la salida para determinar si existe
        algún dispositivo más allá de la línea de cabecera.

        Returns:
            True si hay uno o más dispositivos conectados, False en caso contrario.
        """
        try:
            result = subprocess.run(
                self._prefix[:1] + ["devices"],  # usa solo "adb", no el serial
                check=True,
                capture_output=True,
                text=True,
            )
            # La salida tiene forma:
            #   List of devices attached
            #   emulator-5554    device
            # La primera línea es siempre la cabecera; cualquier línea no vacía
            # adicional indica un dispositivo conectado.
            lines = [
                line.strip()
                for line in result.stdout.splitlines()
                if line.strip() and "List of devices" not in line
            ]
            connected = len(lines) > 0
            logger.debug("is_connected: %s (%d dispositivos)", connected, len(lines))
            return connected
        except subprocess.CalledProcessError as exc:
            logger.error("Error al comprobar dispositivos ADB: %s", exc)
            return False
