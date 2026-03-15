"""
data_collector.py
-----------------
Herramienta de captura de pantalla para recolectar frames de entrenamiento.

Uso:
    python tools/data_collector.py

Controles:
    k  ->  Guarda el frame actual en data/raw/ con timestamp.
    q  ->  Cierra la ventana y termina el script.
"""

import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import cv2
import mss
import numpy as np

try:
    import pygetwindow as gw
    _PYGETWINDOW_AVAILABLE = True
except ImportError:
    _PYGETWINDOW_AVAILABLE = False

# ---------------------------------------------------------------------------
# Rutas base del proyecto (siempre relativas al directorio raíz, no al CWD)
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH  = PROJECT_ROOT / "config.json"
OUTPUT_DIR   = PROJECT_ROOT / "data" / "raw"

WINDOW_NAME  = "Data Collector"


# ---------------------------------------------------------------------------
# Lectura de configuración
# ---------------------------------------------------------------------------

def load_config() -> dict:
    """Carga config.json desde la raíz del proyecto."""
    if not CONFIG_PATH.exists():
        print(f"[WARN] config.json no encontrado en {CONFIG_PATH}. Se usarán valores por defecto.")
        return {}
    with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _find_emulator_window(window_title: str) -> dict | None:
    """
    Busca la ventana del emulador por título usando pygetwindow y devuelve
    su posición y tamaño como región mss.

    Busca por subcadena (case-insensitive), por lo que "BlueStacks App Player"
    encuentra tanto "#3" como cualquier otra instancia numerada.

    Retorna None si pygetwindow no está disponible o la ventana no se encuentra.
    """
    if not _PYGETWINDOW_AVAILABLE:
        print("[WARN] pygetwindow no instalado — usando región manual del config.")
        return None

    title_lower = window_title.lower()
    matches = [w for w in gw.getAllWindows() if title_lower in w.title.lower()]

    if not matches:
        print(f"[WARN] Ventana '{window_title}' no encontrada. "
              "Asegúrate de que BlueStacks esté abierto y visible.")
        return None

    win = matches[0]

    # pygetwindow puede devolver tamaños negativos si la ventana está minimizada
    if win.width <= 0 or win.height <= 0:
        print(f"[WARN] Ventana '{win.title}' está minimizada o sin tamaño válido. "
              "Restaura la ventana e intenta de nuevo.")
        return None

    print(f"[INFO] Ventana detectada: '{win.title}' "
          f"| pos=({win.left}, {win.top}) | size=({win.width}x{win.height})")

    return {
        "top":    win.top,
        "left":   win.left,
        "width":  win.width,
        "height": win.height,
        "mon":    0,  # mon=0 en mss significa coordenadas absolutas de pantalla
    }


def build_capture_region(cfg: dict) -> dict:
    """
    Construye el diccionario de región que acepta mss.

    Prioridad de resolución (de mayor a menor):
      1. Detección automática de ventana por título (config["emulator"]["window_title"])
      2. Sección config["capture"] con top/left/width/height manuales
      3. Resolución base config["emulator"]["resolution_width/height"] en top=0,left=0
      4. Valores hard-coded por defecto (1280x720, top=0, left=0)

    Retorna un dict compatible con mss: {"top", "left", "width", "height", "mon"}
    """
    emulator = cfg.get("emulator", {})

    # --- Intento 1: detección automática por título de ventana ---
    window_title = emulator.get("window_title", "")
    if window_title:
        region = _find_emulator_window(window_title)
        if region:
            return region

    # --- Intento 2: región manual en config["capture"] ---
    capture = cfg.get("capture", {})
    if capture:
        return {
            "top":    int(capture.get("top",    0)),
            "left":   int(capture.get("left",   0)),
            "width":  int(capture.get("width",  emulator.get("resolution_width",  1280))),
            "height": int(capture.get("height", emulator.get("resolution_height", 720))),
            "mon":    int(capture.get("monitor_index", 1)),
        }

    # --- Fallback: resolución base en origen ---
    print("[WARN] No se pudo detectar la ventana del emulador. "
          "Capturando desde top=0, left=0 con resolución base.")
    return {
        "top":    0,
        "left":   0,
        "width":  int(emulator.get("resolution_width",  1280)),
        "height": int(emulator.get("resolution_height", 720)),
        "mon":    1,
    }


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def timestamp_filename(ext: str = "png") -> str:
    """Genera un nombre de archivo con timestamp de alta resolución."""
    now = datetime.now()
    return now.strftime("frame_%Y%m%d_%H%M%S_") + f"{now.microsecond // 1000:03d}.{ext}"


def save_frame(frame: np.ndarray, fmt: str = "png", jpeg_quality: int = 97) -> None:
    """
    Guarda el frame en OUTPUT_DIR con el formato indicado.

    Args:
        frame:         Array BGR de NumPy.
        fmt:           "png" (lossless, recomendado para entrenamiento)
                       o "jpg" (lossy, archivos más pequeños).
        jpeg_quality:  Calidad JPEG 0-100. Solo aplica cuando fmt="jpg".
                       Default 97 — casi sin artefactos visibles.
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    ext = "png" if fmt == "png" else "jpg"
    filename = OUTPUT_DIR / timestamp_filename(ext)

    if ext == "png":
        # PNG lossless: compresión 6 = balance óptimo entre tamaño y velocidad de escritura
        params = [cv2.IMWRITE_PNG_COMPRESSION, 6]
    else:
        params = [cv2.IMWRITE_JPEG_QUALITY, jpeg_quality]

    success = cv2.imwrite(str(filename), frame, params)
    if not success:
        raise IOError(f"cv2.imwrite falló al escribir: {filename}")
    print(f"[SAVED] {filename}  ({ext.upper()})")


# ---------------------------------------------------------------------------
# Loop principal
# ---------------------------------------------------------------------------

def run(region: dict, fmt: str = "png", jpeg_quality: int = 97) -> None:
    """
    Abre la captura de pantalla y el stream en vivo.
    Mantiene el loop hasta que el usuario presione 'q'.

    Args:
        region:        Dict de región mss (top/left/width/height/mon).
        fmt:           Formato de guardado: "png" (lossless) o "jpg".
        jpeg_quality:  Calidad JPEG 0-100. Ignorado si fmt="png".
    """
    print(f"[INFO] Región de captura: {region}")
    print(f"[INFO] Directorio de salida: {OUTPUT_DIR}")
    print(f"[INFO] Formato de guardado: {fmt.upper()}"
          + (f" (calidad {jpeg_quality})" if fmt == "jpg" else " (lossless)"))
    print("[INFO] Presiona  k  para guardar un frame.")
    print("[INFO] Presiona  q  para salir.")

    with mss.mss() as sct:
        while True:
            # --- Captura de pantalla ---
            try:
                raw = sct.grab(region)
            except Exception as exc:
                print(f"[ERROR] Fallo en la captura de pantalla: {exc}", file=sys.stderr)
                # Pausa breve y reintento para no saturar la CPU en caso de error transitorio
                time.sleep(0.1)
                continue

            # Convertir de BGRA (formato mss) a BGR (formato OpenCV)
            frame = cv2.cvtColor(np.array(raw), cv2.COLOR_BGRA2BGR)

            # --- Mostrar stream en vivo ---
            cv2.imshow(WINDOW_NAME, frame)

            # --- Procesar teclas (espera máx. 1 ms para no bloquear el stream) ---
            key = cv2.waitKey(1) & 0xFF

            if key == ord("k"):
                # Guardar frame actual
                try:
                    save_frame(frame, fmt=fmt, jpeg_quality=jpeg_quality)
                except IOError as exc:
                    print(f"[ERROR] No se pudo guardar el frame: {exc}", file=sys.stderr)

            elif key == ord("q"):
                print("[INFO] Saliendo...")
                break

            # Salida alternativa si el usuario cierra la ventana con la 'X'
            if cv2.getWindowProperty(WINDOW_NAME, cv2.WND_PROP_VISIBLE) < 1:
                print("[INFO] Ventana cerrada por el usuario.")
                break


# ---------------------------------------------------------------------------
# Punto de entrada
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    cfg    = load_config()
    region = build_capture_region(cfg)

    capture_cfg  = cfg.get("capture", {})
    save_fmt     = capture_cfg.get("save_format",   "png")
    jpeg_quality = int(capture_cfg.get("jpeg_quality", 97))

    try:
        run(region, fmt=save_fmt, jpeg_quality=jpeg_quality)
    except KeyboardInterrupt:
        print("\n[INFO] Interrumpido con Ctrl+C.")
    finally:
        # Garantizar liberación de ventanas OpenCV sin importar cómo termine el script
        cv2.destroyAllWindows()
