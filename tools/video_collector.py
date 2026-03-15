"""
video_collector.py
------------------
Herramienta de grabación de video y extracción inteligente de fotogramas.

Menú principal:
    1. Grabar Video   — captura la región del emulador a un archivo .avi
    2. Smart Extract  — lee un video y guarda solo los frames con cambios visuales

Controles durante la grabación:
    r  ->  Inicia / detiene la grabación
    q  ->  Cierra la ventana y vuelve al menú

Uso:
    python tools/video_collector.py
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
# Rutas base del proyecto
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH  = PROJECT_ROOT / "config.json"
OUTPUT_DIR   = PROJECT_ROOT / "data" / "raw"
VIDEO_DIR    = PROJECT_ROOT / "data" / "videos"

WINDOW_NAME  = "Video Collector"

# ---------------------------------------------------------------------------
# Configuración de grabación
# ---------------------------------------------------------------------------
RECORD_FPS    = 20       # FPS de grabación (ajusta según rendimiento de tu PC)
FOURCC        = "XVID"   # Codec: XVID (AVI) es muy compatible y estable en Windows

# ---------------------------------------------------------------------------
# Parámetros de Smart Extract
# ---------------------------------------------------------------------------
DEFAULT_MIN_INTERVAL_S = 0.5    # Mínimo tiempo entre frames guardados (segundos)
DEFAULT_DIFF_THRESHOLD = 8.0    # Diferencia media mínima (0-255) para considerar cambio
DEFAULT_USE_ABSDIFF    = True   # True = filtro visual; False = solo filtro por tiempo


# ---------------------------------------------------------------------------
# Lectura de configuración (mismo patrón que data_collector.py)
# ---------------------------------------------------------------------------

def load_config() -> dict:
    if not CONFIG_PATH.exists():
        print(f"[WARN] config.json no encontrado en {CONFIG_PATH}. Usando valores por defecto.")
        return {}
    with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _find_emulator_window(window_title: str) -> dict | None:
    if not _PYGETWINDOW_AVAILABLE:
        print("[WARN] pygetwindow no instalado — usando región manual del config.")
        return None

    title_lower = window_title.lower()
    matches = [w for w in gw.getAllWindows() if title_lower in w.title.lower()]

    if not matches:
        print(f"[WARN] Ventana '{window_title}' no encontrada.")
        return None

    win = matches[0]
    if win.width <= 0 or win.height <= 0:
        print(f"[WARN] Ventana '{win.title}' está minimizada o sin tamaño válido.")
        return None

    print(f"[INFO] Ventana detectada: '{win.title}' "
          f"| pos=({win.left}, {win.top}) | size=({win.width}x{win.height})")
    return {
        "top":    win.top,
        "left":   win.left,
        "width":  win.width,
        "height": win.height,
        "mon":    0,
    }


def build_capture_region(cfg: dict) -> dict:
    emulator = cfg.get("emulator", {})

    window_title = emulator.get("window_title", "")
    if window_title:
        region = _find_emulator_window(window_title)
        if region:
            return region

    capture = cfg.get("capture", {})
    if capture:
        return {
            "top":    int(capture.get("top",    0)),
            "left":   int(capture.get("left",   0)),
            "width":  int(capture.get("width",  emulator.get("resolution_width",  1280))),
            "height": int(capture.get("height", emulator.get("resolution_height", 720))),
            "mon":    int(capture.get("monitor_index", 1)),
        }

    print("[WARN] No se pudo detectar la ventana. Capturando desde top=0, left=0.")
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

def timestamp_str() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def new_video_path() -> Path:
    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    return VIDEO_DIR / f"recording_{timestamp_str()}.avi"


def new_frame_path(index: int, ext: str = "png") -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    return OUTPUT_DIR / f"frame_{timestamp_str()}_{index:05d}.{ext}"


# ---------------------------------------------------------------------------
# Opción 1: Grabar Video
# ---------------------------------------------------------------------------

def record_video(region: dict) -> None:
    """
    Muestra stream en vivo del emulador.
    - Presiona 'r' para iniciar/detener la grabación.
    - Presiona 'q' para salir.
    El video se guarda en data/videos/ como archivo .avi (XVID).
    """
    w, h   = region["width"], region["height"]
    fourcc = cv2.VideoWriter_fourcc(*FOURCC)

    writer:    cv2.VideoWriter | None = None
    recording: bool = False
    video_path: Path | None = None
    frame_count: int = 0

    print("\n[INFO] Stream en vivo abierto.")
    print(f"[INFO] Región: {region}")
    print("[INFO] Presiona  r  para INICIAR/DETENER la grabación.")
    print("[INFO] Presiona  q  para salir al menú principal.\n")

    with mss.mss() as sct:
        while True:
            # --- Captura ---
            try:
                raw = sct.grab(region)
            except Exception as exc:
                print(f"[ERROR] Captura fallida: {exc}", file=sys.stderr)
                time.sleep(0.05)
                continue

            frame = cv2.cvtColor(np.array(raw), cv2.COLOR_BGRA2BGR)

            # --- Escribir frame al video si está activa la grabación ---
            if recording and writer is not None:
                writer.write(frame)
                frame_count += 1

            # --- Overlay de estado en el preview ---
            preview = frame.copy()
            if recording:
                cv2.circle(preview, (20, 20), 10, (0, 0, 255), -1)          # punto rojo
                cv2.putText(preview, f"REC  {frame_count} frames",
                            (38, 27), cv2.FONT_HERSHEY_SIMPLEX, 0.65,
                            (0, 0, 255), 2, cv2.LINE_AA)
            else:
                cv2.putText(preview, "LISTO — presiona R para grabar",
                            (10, 27), cv2.FONT_HERSHEY_SIMPLEX, 0.65,
                            (0, 200, 0), 2, cv2.LINE_AA)

            cv2.imshow(WINDOW_NAME, preview)

            key = cv2.waitKey(1) & 0xFF

            if key == ord("r"):
                if not recording:
                    # Iniciar grabación
                    video_path  = new_video_path()
                    writer      = cv2.VideoWriter(str(video_path), fourcc,
                                                  RECORD_FPS, (w, h))
                    frame_count = 0
                    recording   = True
                    print(f"[REC] Grabando → {video_path}")
                else:
                    # Detener grabación
                    recording = False
                    if writer:
                        writer.release()
                        writer = None
                    print(f"[SAVED] Video guardado: {video_path}  ({frame_count} frames)")
                    video_path = None

            elif key == ord("q"):
                break

            if cv2.getWindowProperty(WINDOW_NAME, cv2.WND_PROP_VISIBLE) < 1:
                break

    # Asegurar que el writer se libere si el usuario salió sin parar la grabación
    if recording and writer is not None:
        writer.release()
        print(f"[SAVED] Video guardado al salir: {video_path}  ({frame_count} frames)")

    cv2.destroyAllWindows()
    print("[INFO] Grabación finalizada.\n")


# ---------------------------------------------------------------------------
# Opción 2: Smart Extract
# ---------------------------------------------------------------------------

def _frames_are_different(prev_gray: np.ndarray,
                           curr_gray: np.ndarray,
                           threshold: float) -> bool:
    """
    Devuelve True si la diferencia media entre dos frames en escala de grises
    supera el umbral. Usa cv2.absdiff para máxima eficiencia.
    """
    diff = cv2.absdiff(prev_gray, curr_gray)
    return float(diff.mean()) >= threshold


def smart_extract(video_path: str,
                  min_interval_s: float = DEFAULT_MIN_INTERVAL_S,
                  diff_threshold: float = DEFAULT_DIFF_THRESHOLD,
                  use_absdiff:    bool  = DEFAULT_USE_ABSDIFF) -> None:
    """
    Lee un video y extrae solo los frames relevantes a data/raw/.

    Estrategia de filtrado (doble capa):
      1. Filtro temporal  — nunca guarda dos frames más cercanos que min_interval_s.
      2. Filtro visual    — solo guarda si la diferencia media (absdiff) con el
                           último frame guardado supera diff_threshold (0-255).
                           Se puede desactivar con use_absdiff=False.

    Esto evita datasets con miles de imágenes prácticamente idénticas.
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"[ERROR] No se pudo abrir el video: {video_path}")
        return

    total_frames  = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    video_fps     = cap.get(cv2.CAP_PROP_FPS) or RECORD_FPS
    duration_s    = total_frames / video_fps
    frame_interval = max(1, int(video_fps * min_interval_s))  # salto mínimo en frames

    print(f"\n[INFO] Video: {video_path}")
    print(f"[INFO] Duración: {duration_s:.1f}s | FPS: {video_fps:.1f} | "
          f"Total frames: {total_frames}")
    print(f"[INFO] Intervalo mínimo: {min_interval_s}s  "
          f"(= 1 frame cada {frame_interval} frames del video)")
    if use_absdiff:
        print(f"[INFO] Filtro visual absdiff activo  (umbral={diff_threshold})")
    else:
        print("[INFO] Filtro visual desactivado — solo filtro por tiempo")
    print(f"[INFO] Destino: {OUTPUT_DIR}\n")

    saved_count  = 0
    last_saved_gray: np.ndarray | None = None
    frame_idx    = 0
    next_allowed = 0  # índice del primer frame que puede procesarse

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        # --- Filtro temporal: saltar si aún no llegamos al intervalo mínimo ---
        if frame_idx < next_allowed:
            frame_idx += 1
            continue

        curr_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        # --- Filtro visual: comparar con el último frame guardado ---
        should_save = True
        if use_absdiff and last_saved_gray is not None:
            should_save = _frames_are_different(last_saved_gray, curr_gray,
                                                diff_threshold)

        if should_save:
            out_path = new_frame_path(saved_count)
            params   = [cv2.IMWRITE_PNG_COMPRESSION, 6]
            if cv2.imwrite(str(out_path), frame, params):
                print(f"  [+] frame {frame_idx:>6}  →  {out_path.name}")
                saved_count    += 1
                last_saved_gray = curr_gray
            else:
                print(f"[WARN] No se pudo escribir {out_path}", file=sys.stderr)

        next_allowed = frame_idx + frame_interval
        frame_idx   += 1

        # Progreso cada 500 frames procesados
        if frame_idx % 500 == 0:
            pct = frame_idx / total_frames * 100 if total_frames > 0 else 0
            print(f"  ... {frame_idx}/{total_frames} frames procesados "
                  f"({pct:.0f}%)  |  guardados: {saved_count}")

    cap.release()
    ratio = saved_count / total_frames * 100 if total_frames > 0 else 0
    print(f"\n[DONE] Extracción completada.")
    print(f"       Frames guardados : {saved_count}")
    print(f"       Frames del video : {total_frames}")
    print(f"       Tasa de retención: {ratio:.1f}%")
    print(f"       Destino          : {OUTPUT_DIR}\n")


# ---------------------------------------------------------------------------
# Menú interactivo
# ---------------------------------------------------------------------------

def menu_record(cfg: dict) -> None:
    region = build_capture_region(cfg)
    try:
        record_video(region)
    except KeyboardInterrupt:
        cv2.destroyAllWindows()
        print("\n[INFO] Grabación interrumpida con Ctrl+C.")


def menu_extract() -> None:
    print("\n--- Smart Extract ---")

    # Listar videos disponibles en data/videos/
    video_files = sorted(VIDEO_DIR.glob("*.avi")) + sorted(VIDEO_DIR.glob("*.mp4"))
    if video_files:
        print("Videos disponibles en data/videos/:")
        for i, vf in enumerate(video_files, 1):
            size_mb = vf.stat().st_size / (1024 * 1024)
            print(f"  [{i}] {vf.name}  ({size_mb:.1f} MB)")
        print()

    video_path = input("Ruta del video (o número de la lista): ").strip()

    # Permitir selección por número
    if video_path.isdigit():
        idx = int(video_path) - 1
        if 0 <= idx < len(video_files):
            video_path = str(video_files[idx])
        else:
            print("[ERROR] Número fuera de rango.")
            return

    if not Path(video_path).exists():
        print(f"[ERROR] Archivo no encontrado: {video_path}")
        return

    # Parámetros de extracción
    print(f"\nIntervalo mínimo entre frames guardados (default: {DEFAULT_MIN_INTERVAL_S}s)")
    raw = input(f"  Intervalo (segundos) [{DEFAULT_MIN_INTERVAL_S}]: ").strip()
    min_interval = float(raw) if raw else DEFAULT_MIN_INTERVAL_S

    print(f"\nUmbral de diferencia visual absdiff (0-255, default: {DEFAULT_DIFF_THRESHOLD})")
    print("  0 = guardar todos los frames del intervalo | mayor = más selectivo")
    raw = input(f"  Umbral [{DEFAULT_DIFF_THRESHOLD}]: ").strip()
    diff_threshold = float(raw) if raw else DEFAULT_DIFF_THRESHOLD
    use_absdiff = diff_threshold > 0

    smart_extract(
        video_path    = video_path,
        min_interval_s = min_interval,
        diff_threshold  = diff_threshold,
        use_absdiff     = use_absdiff,
    )


def print_menu() -> None:
    print("=" * 50)
    print("       VIDEO COLLECTOR — Menú Principal")
    print("=" * 50)
    print("  1. Grabar Video")
    print("  2. Smart Extract (extraer fotogramas)")
    print("  q. Salir")
    print("=" * 50)


def main() -> None:
    cfg = load_config()

    while True:
        print_menu()
        choice = input("Opción: ").strip().lower()

        if choice == "1":
            menu_record(cfg)
        elif choice == "2":
            menu_extract()
        elif choice in ("q", "quit", "exit", "salir"):
            print("Hasta luego.")
            break
        else:
            print("[WARN] Opción no válida. Elige 1, 2 o q.\n")


# ---------------------------------------------------------------------------
# Punto de entrada
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[INFO] Interrumpido con Ctrl+C.")
    finally:
        cv2.destroyAllWindows()
