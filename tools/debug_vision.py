"""
debug_vision.py
---------------
Herramienta de diagnóstico visual: muestra en tiempo real qué detecta el modelo
YOLO sobre el emulador, con bounding boxes, nombre de clase y confianza.

Uso:
    python tools/debug_vision.py

Controles:
    s  ->  Guarda el frame anotado actual en logs/debug_YYYYMMDD_HHMMSS.png
    q  ->  Cierra la ventana y termina el script.
"""

import json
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
LOGS_DIR     = PROJECT_ROOT / "logs"

WINDOW_NAME  = "Debug Vision — YOLO"

# Colores BGR por clase (cicla si hay más clases que colores)
_PALETTE = [
    (0, 255, 0),    # verde
    (0, 0, 255),    # rojo
    (255, 0, 0),    # azul
    (0, 255, 255),  # amarillo
    (255, 0, 255),  # magenta
    (255, 165, 0),  # naranja
    (0, 128, 255),  # naranja claro
    (128, 0, 255),  # violeta
]


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

def load_config() -> dict:
    if not CONFIG_PATH.exists():
        print(f"[WARN] config.json no encontrado en {CONFIG_PATH}. Usando valores por defecto.")
        return {}
    with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------------------
# Región de captura (reutiliza la misma lógica que data_collector.py)
# ---------------------------------------------------------------------------

def _find_emulator_window(window_title: str) -> dict | None:
    if not _PYGETWINDOW_AVAILABLE:
        print("[WARN] pygetwindow no instalado — usando región del config.")
        return None
    title_lower = window_title.lower()
    matches = [w for w in gw.getAllWindows() if title_lower in w.title.lower()]
    if not matches:
        print(f"[WARN] Ventana '{window_title}' no encontrada.")
        return None
    win = matches[0]
    if win.width <= 0 or win.height <= 0:
        print(f"[WARN] Ventana '{win.title}' minimizada o sin tamaño válido.")
        return None
    print(f"[INFO] Ventana detectada: '{win.title}' | pos=({win.left}, {win.top}) | size=({win.width}x{win.height})")
    return {"top": win.top, "left": win.left, "width": win.width, "height": win.height, "mon": 0}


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
    print("[WARN] Capturando desde top=0, left=0 con resolución base.")
    return {
        "top": 0, "left": 0,
        "width":  int(emulator.get("resolution_width",  1280)),
        "height": int(emulator.get("resolution_height", 720)),
        "mon": 1,
    }


# ---------------------------------------------------------------------------
# Carga del modelo YOLO
# ---------------------------------------------------------------------------

def load_model(cfg: dict):
    try:
        from ultralytics import YOLO
    except ImportError:
        print("[ERROR] ultralytics no instalado. Ejecuta: pip install ultralytics", file=sys.stderr)
        sys.exit(1)

    model_path = Path(cfg.get("yolo", {}).get("model_path", "models/best.pt"))
    if not model_path.is_absolute():
        model_path = PROJECT_ROOT / model_path

    if not model_path.exists():
        print(f"[ERROR] Modelo no encontrado: {model_path}", file=sys.stderr)
        sys.exit(1)

    model = YOLO(str(model_path))
    class_names = list(model.names.values()) if hasattr(model, "names") else []
    print(f"[INFO] Modelo cargado: {model_path.name}")
    print(f"[INFO] Clases del modelo ({len(class_names)}): {class_names}")
    return model, class_names


# ---------------------------------------------------------------------------
# Dibujo de detecciones sobre el frame
# ---------------------------------------------------------------------------

def draw_detections(frame: np.ndarray, detections: list[dict], class_names: list[str]) -> np.ndarray:
    """Dibuja bounding boxes con etiqueta clase+confianza sobre una copia del frame."""
    out = frame.copy()
    for det in detections:
        x1, y1, x2, y2 = det["bbox"]
        class_id   = det["class_id"]
        class_name = det["class_name"]
        confidence = det["confidence"]

        color = _PALETTE[class_id % len(_PALETTE)]
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)

        label = f"{class_name}  {confidence:.2f}"
        (tw, th), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)
        label_y = max(y1 - 6, th + 4)
        cv2.rectangle(out, (x1, label_y - th - 4), (x1 + tw + 4, label_y + baseline), color, -1)
        cv2.putText(out, label, (x1 + 2, label_y), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1, cv2.LINE_AA)

    # HUD: total de detecciones en la esquina superior izquierda
    hud = f"Detecciones: {len(detections)}"
    cv2.putText(out, hud, (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.putText(out, hud, (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 0, 0),     1, cv2.LINE_AA)

    return out


# ---------------------------------------------------------------------------
# Loop principal
# ---------------------------------------------------------------------------

def run(cfg: dict) -> None:
    region      = build_capture_region(cfg)
    model, class_names = load_model(cfg)
    threshold   = float(cfg.get("yolo", {}).get("confidence_threshold", 0.8))

    print(f"[INFO] Threshold de confianza: {threshold}")
    print(f"[INFO] Región de captura: {region}")
    print("[INFO] Presiona  s  para guardar el frame anotado.")
    print("[INFO] Presiona  q  para salir.")

    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    with mss.mss() as sct:
        while True:
            try:
                raw = sct.grab(region)
            except Exception as exc:
                print(f"[ERROR] Captura fallida: {exc}", file=sys.stderr)
                time.sleep(0.1)
                continue

            frame = cv2.cvtColor(np.array(raw), cv2.COLOR_BGRA2BGR)

            # --- Inferencia ---
            try:
                results = model(frame, verbose=False)
            except Exception as exc:
                print(f"[ERROR] Inferencia fallida: {exc}", file=sys.stderr)
                time.sleep(0.1)
                continue

            detections: list[dict] = []
            for result in results:
                if result.boxes is None:
                    continue
                for box in result.boxes:
                    conf = float(box.conf[0])
                    if conf < threshold:
                        continue
                    x1, y1, x2, y2 = (int(v) for v in box.xyxy[0])
                    cid  = int(box.cls[0])
                    name = class_names[cid] if cid < len(class_names) else str(cid)
                    detections.append({"bbox": [x1, y1, x2, y2], "confidence": conf,
                                       "class_id": cid, "class_name": name})

            # Log en consola solo cuando hay detecciones
            if detections:
                best = max(detections, key=lambda d: d["confidence"])
                print(f"[DET] {len(detections)} objeto(s) — mejor: '{best['class_name']}' conf={best['confidence']:.3f} bbox={best['bbox']}")

            # --- Dibujar y mostrar ---
            annotated = draw_detections(frame, detections, class_names)
            cv2.imshow(WINDOW_NAME, annotated)

            key = cv2.waitKey(1) & 0xFF

            if key == ord("s"):
                ts       = datetime.now().strftime("%Y%m%d_%H%M%S")
                out_path = LOGS_DIR / f"debug_{ts}.png"
                cv2.imwrite(str(out_path), annotated)
                print(f"[SAVED] {out_path}")

            elif key == ord("q"):
                print("[INFO] Saliendo...")
                break

            if cv2.getWindowProperty(WINDOW_NAME, cv2.WND_PROP_VISIBLE) == -1.0:
                print("[INFO] Ventana cerrada por el usuario.")
                break


# ---------------------------------------------------------------------------
# Punto de entrada
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    cfg = load_config()
    try:
        run(cfg)
    except KeyboardInterrupt:
        print("\n[INFO] Interrumpido con Ctrl+C.")
    finally:
        cv2.destroyAllWindows()
