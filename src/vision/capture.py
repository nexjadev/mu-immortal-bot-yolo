"""
capture.py — Captura de pantalla del emulador usando mss.

Responsabilidad única: obtener el frame actual de la región del emulador
y devolverlo como array BGR de NumPy listo para inferencia o visualización.
"""

import logging
from typing import Any

import cv2
import mss
import numpy as np

try:
    import pygetwindow as gw
    _PYGETWINDOW_AVAILABLE = True
except ImportError:
    _PYGETWINDOW_AVAILABLE = False

logger = logging.getLogger(__name__)

# Región de captura por defecto (toda la pantalla del monitor 1)
_DEFAULT_REGION: dict[str, int] = {
    "mon": 1,
    "top": 0,
    "left": 0,
    "width": 1280,
    "height": 720,
}


def _find_emulator_window(window_title: str) -> dict[str, int] | None:
    """Busca la ventana del emulador por subcadena de título y devuelve su región.

    Args:
        window_title: Subcadena del título a buscar (case-insensitive).

    Returns:
        Dict mss-compatible con top/left/width/height/mon, o None si no encontrada.
    """
    if not _PYGETWINDOW_AVAILABLE:
        logger.warning("pygetwindow no disponible — usando región manual del config.")
        return None

    title_lower = window_title.lower()
    matches = [w for w in gw.getAllWindows() if title_lower in w.title.lower()]

    if not matches:
        logger.warning("Ventana '%s' no encontrada. ¿Está BlueStacks abierto?", window_title)
        return None

    win = matches[0]

    if win.width <= 0 or win.height <= 0:
        logger.warning("Ventana '%s' minimizada o sin tamaño válido.", win.title)
        return None

    logger.info(
        "Ventana detectada: '%s' | pos=(%d, %d) | size=(%dx%d)",
        win.title, win.left, win.top, win.width, win.height,
    )
    # mon=0 en mss = coordenadas absolutas de pantalla (independiente del monitor)
    return {"top": win.top, "left": win.left, "width": win.width, "height": win.height, "mon": 0}


def build_region(config: dict[str, Any]) -> dict[str, int]:
    """Construye el dict de región para mss a partir del config.

    Prioridad:
    1. Detección automática por config["emulator"]["window_title"] (pygetwindow).
    2. Sección config["capture"] con coordenadas manuales.
    3. config["emulator"]["resolution_width/height"] en top=0, left=0.
    4. Valores hard-coded por defecto (1280×720, monitor 1).

    Args:
        config: Diccionario cargado desde config.json.

    Returns:
        Dict con claves "mon", "top", "left", "width", "height" listo para mss.
    """
    emulator = config.get("emulator", {})

    # 1. Detección automática por título de ventana
    window_title = emulator.get("window_title", "")
    if window_title:
        region = _find_emulator_window(window_title)
        if region:
            return region

    # 2. Región manual en config["capture"]
    capture_cfg = config.get("capture", {})
    if capture_cfg:
        region = dict(_DEFAULT_REGION)
        region["mon"]    = int(capture_cfg.get("monitor_index", region["mon"]))
        region["top"]    = int(capture_cfg.get("top",    region["top"]))
        region["left"]   = int(capture_cfg.get("left",   region["left"]))
        region["width"]  = int(capture_cfg.get("width",  region["width"]))
        region["height"] = int(capture_cfg.get("height", region["height"]))
        logger.debug("Región manual desde config: %s", region)
        return region

    # 3/4. Fallback: resolución base en origen
    logger.warning("Ventana no detectada — capturando desde top=0, left=0 con resolución base.")
    region = dict(_DEFAULT_REGION)
    if emulator.get("resolution_width"):
        region["width"] = int(emulator["resolution_width"])
    if emulator.get("resolution_height"):
        region["height"] = int(emulator["resolution_height"])
    logger.debug("Región fallback: %s", region)
    return region


class ScreenCapture:
    """Captura continua del emulador usando mss como context manager.

    Mantiene una instancia mss abierta entre capturas para mayor rendimiento.
    Usar como context manager para garantizar la liberación de recursos:

        with ScreenCapture(config) as cap:
            frame = cap.grab()

    Args:
        config: Diccionario cargado desde config.json.
    """

    def __init__(self, config: dict[str, Any]) -> None:
        self._region = build_region(config)
        self._sct: mss.base.MSSBase | None = None

    def __enter__(self) -> "ScreenCapture":
        self._sct = mss.mss().__enter__()
        logger.info("ScreenCapture iniciado — región: %s", self._region)
        return self

    def __exit__(self, *args: Any) -> None:
        if self._sct is not None:
            self._sct.__exit__(*args)
            self._sct = None
        logger.debug("ScreenCapture cerrado")

    def grab(self) -> np.ndarray:
        """Captura un frame de la región configurada.

        Returns:
            Array NumPy BGR con shape (height, width, 3) y dtype uint8.

        Raises:
            RuntimeError: Si se llama fuera del context manager.
        """
        if self._sct is None:
            raise RuntimeError(
                "ScreenCapture debe usarse como context manager (with ScreenCapture(...) as cap)."
            )
        screenshot = self._sct.grab(self._region)
        # mss devuelve BGRA — convertir a BGR para compatibilidad con OpenCV/YOLO
        frame = cv2.cvtColor(np.array(screenshot), cv2.COLOR_BGRA2BGR)
        return frame

    @property
    def region(self) -> dict[str, int]:
        """Región de captura activa."""
        return dict(self._region)
