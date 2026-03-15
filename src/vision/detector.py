"""
detector.py — Inferencia YOLO sobre frames del emulador.

Responsabilidad única: cargar el modelo YOLOv11/v8/v10 y ejecutar inferencia
sobre un frame BGR, devolviendo detecciones normalizadas. No sabe nada
de captura ni de acciones ADB.
"""

import logging
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


class Detector:
    """Wrapper de inferencia YOLO con interfaz normalizada.

    Carga el modelo una sola vez en el constructor y reutiliza la instancia
    para todas las detecciones posteriores, evitando el overhead de carga
    en cada frame.

    Args:
        config: Diccionario cargado desde config.json.
            Usa config["yolo"]["model_path"] y config["yolo"]["confidence_threshold"].

    Raises:
        FileNotFoundError: Si el archivo de pesos .pt no existe.
        ImportError: Si ultralytics no está instalado.
    """

    def __init__(self, config: dict[str, Any]) -> None:
        yolo_cfg = config.get("yolo", {})
        self._threshold: float = float(yolo_cfg.get("confidence_threshold", 0.8))
        model_path = Path(yolo_cfg.get("model_path", "models/best.pt"))

        if not model_path.exists():
            raise FileNotFoundError(
                f"Modelo YOLO no encontrado: {model_path}. "
                "Entrena o descarga el archivo .pt y colócalo en models/."
            )

        try:
            from ultralytics import YOLO  # importación diferida — no falla en entornos sin GPU
            self._model = YOLO(str(model_path))
            logger.info("Modelo YOLO cargado desde %s", model_path)
        except ImportError as exc:
            raise ImportError(
                "ultralytics no está instalado. Ejecuta: pip install ultralytics"
            ) from exc

        self._class_names: list[str] = list(self._model.names.values()) if hasattr(self._model, "names") else []
        logger.debug("Clases del modelo: %s", self._class_names)

    def detect(self, frame: np.ndarray) -> list[dict]:
        """Ejecuta inferencia YOLO sobre un frame BGR.

        Args:
            frame: Array NumPy BGR con shape (H, W, 3) y dtype uint8.

        Returns:
            Lista de detecciones filtradas por umbral de confianza:
            [
                {
                    "bbox": [x1, y1, x2, y2],   # píxeles absolutos, int
                    "confidence": float,          # entre 0.0 y 1.0
                    "class_id": int,
                    "class_name": str,
                }
            ]
            Lista vacía si no hay detecciones por encima del umbral.
        """
        try:
            results = self._model(frame, verbose=False)
        except Exception as exc:
            logger.error("Error durante inferencia YOLO: %s", exc)
            return []

        detections: list[dict] = []
        for result in results:
            if result.boxes is None:
                continue
            for box in result.boxes:
                confidence = float(box.conf[0])
                if confidence < self._threshold:
                    continue
                x1, y1, x2, y2 = (int(v) for v in box.xyxy[0])
                class_id = int(box.cls[0])
                class_name = self._class_names[class_id] if class_id < len(self._class_names) else str(class_id)
                detections.append({
                    "bbox": [x1, y1, x2, y2],
                    "confidence": confidence,
                    "class_id": class_id,
                    "class_name": class_name,
                })

        if detections:
            logger.debug("%d detección(es) — mejor confianza=%.3f", len(detections), max(d["confidence"] for d in detections))

        return detections

    def detect_classes(self, frame: np.ndarray, class_names: list[str]) -> list[dict]:
        """Detecta solo las clases especificadas, ignorando el resto.

        Útil para el cooldown activo: buscar exclusivamente el indicador
        de éxito en lugar de todos los objetos del modelo.

        Args:
            frame: Array NumPy BGR.
            class_names: Lista de nombres de clase a retener (ej. ["cargando", "ciudad"]).

        Returns:
            Subconjunto de detect() filtrado por class_name.
        """
        all_detections = self.detect(frame)
        return [d for d in all_detections if d["class_name"] in class_names]

    @property
    def class_names(self) -> list[str]:
        """Nombres de clase del modelo cargado."""
        return list(self._class_names)
