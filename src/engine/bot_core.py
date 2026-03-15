"""
bot_core.py — Núcleo de ejecución del bot con máquina de estados.

Flujo de acción (6 pasos del plan):
  1. SCANNING  — YOLO busca el objetivo principal.
  2. Detección — confianza >= threshold → calcular centro.
  3. Acción    — human_tap humanizado.
  4. COOLDOWN  — bloqueo de clics, observación visual activa (max 10s).
  5. Validación — comparación visual frame a frame.
  6. Resolución — 3 caminos: SUCCESS / LAG_TIMEOUT (reintento) / UNKNOWN_ERROR.
"""

import logging
import random
import time
from typing import Any

import cv2
import numpy as np

from src.action.adb_controller import ADBController
from src.engine.states import ActionResult, BotState
from src.vision.capture import ScreenCapture
from src.vision.detector import Detector

# Umbral de diferencia media de píxeles para confirmar cambio visual.
_VISUAL_CHANGE_THRESHOLD: float = 8.0

# Intervalo de muestreo durante el cooldown activo.
_COOLDOWN_SAMPLE_INTERVAL: float = 0.1

# Timeout máximo del cooldown (segundos). Pasado este tiempo sin éxito → LAG/ERROR.
_COOLDOWN_TIMEOUT: float = 10.0

# Pausa cuando no hay detecciones, para no saturar CPU.
_IDLE_SLEEP: float = 0.05

# Máximo de reintentos consecutivos ante LAG_TIMEOUT antes de entrar en ERROR.
_MAX_RETRIES: int = 1


class BotCore:
    """Núcleo del bot: percepción → decisión → acción → cooldown → resolución.

    Implementa la máquina de estados definida en src.engine.states.
    No contiene lógica de visión ni de ADB directamente.

    Args:
        config: Diccionario cargado desde config.json.
    """

    def __init__(self, config: dict[str, Any]) -> None:
        self._config = config
        self._logger = logging.getLogger(__name__)

        # --- YOLO ---
        yolo_cfg = config.get("yolo", {})
        self._confidence_threshold: float = float(
            yolo_cfg.get("confidence_threshold", 0.8)
        )

        # --- Cooldown ---
        action_cfg = config.get("action", config.get("cooldown", {}))
        self._cooldown_min: float = float(
            action_cfg.get("cooldown_min_seconds", action_cfg.get("min_seconds", 0.5))
        )
        self._cooldown_max: float = float(
            action_cfg.get("cooldown_max_seconds", action_cfg.get("max_seconds", 2.0))
        )

        # --- Infraestructura ---
        self.controller = ADBController()
        self._capture = ScreenCapture(config)
        self._detector = Detector(config)

        # --- Estado ---
        self.state: BotState = BotState.STOPPED
        self.running: bool = False

        self._logger.debug(
            "BotCore inicializado — threshold=%.2f cooldown=[%.2fs, %.2fs] timeout=%.1fs",
            self._confidence_threshold,
            self._cooldown_min,
            self._cooldown_max,
            _COOLDOWN_TIMEOUT,
        )

    # ------------------------------------------------------------------
    # Bucle principal
    # ------------------------------------------------------------------

    def run(self) -> None:
        """Inicia el bucle principal de percepción-acción con máquina de estados."""
        self._logger.info("BotCore iniciando — estado inicial: SCANNING")
        self.running = True
        self.state = BotState.SCANNING
        retry_count: int = 0

        with self._capture:
            while self.running:

                if self.state == BotState.SCANNING:
                    retry_count = 0
                    frame = self._capture_frame()
                    best = self._best_detection(frame)

                    if best is None:
                        time.sleep(_IDLE_SLEEP)
                        continue

                    cx, cy = self._bbox_center(best["bbox"])
                    self._logger.info(
                        "Objetivo detectado en (%d, %d) — confianza=%.3f",
                        cx, cy, best["confidence"],
                    )
                    self.controller.human_tap(cx, cy)
                    self.state = BotState.COOLDOWN
                    self._logger.info("Estado → COOLDOWN")

                elif self.state == BotState.COOLDOWN:
                    pre_tap_frame = self._capture_frame()
                    result = self._wait_for_resolution(pre_tap_frame)
                    self._handle_resolution(result, pre_tap_frame, retry_count)
                    if result == ActionResult.LAG_TIMEOUT:
                        retry_count += 1

                elif self.state == BotState.RETRYING:
                    frame = self._capture_frame()
                    best = self._best_detection(frame)
                    if best is not None:
                        cx, cy = self._bbox_center(best["bbox"])
                        self._logger.info(
                            "Reintento — tap en (%d, %d) confianza=%.3f",
                            cx, cy, best["confidence"],
                        )
                        self.controller.human_tap(cx, cy)
                        self.state = BotState.COOLDOWN
                        self._logger.info("Estado → COOLDOWN (reintento)")
                    else:
                        # El objetivo ya no está: la acción anterior surtió efecto
                        self._logger.info(
                            "Objetivo no visible en reintento — asumiendo éxito tardío"
                        )
                        self.state = BotState.SCANNING

                elif self.state == BotState.ERROR:
                    self._logger.error(
                        "Estado ERROR: pantalla inesperada. Bot pausado. "
                        "Presiona Ctrl+C o el kill-switch para detener."
                    )
                    time.sleep(2.0)

                elif self.state == BotState.STOPPED:
                    break

        self.state = BotState.STOPPED
        self._logger.info("BotCore detenido — estado final: STOPPED")

    # ------------------------------------------------------------------
    # Resolución del cooldown (3 caminos)
    # ------------------------------------------------------------------

    def _wait_for_resolution(self, pre_action_frame: np.ndarray) -> ActionResult:
        """Espera activa post-acción y devuelve el resultado del ciclo.

        Compara frames cada _COOLDOWN_SAMPLE_INTERVAL segundos contra el frame
        pre-acción. Timeout máximo: _COOLDOWN_TIMEOUT segundos.

        Caminos posibles:
        - SUCCESS       : cambio visual detectado antes del timeout.
        - LAG_TIMEOUT   : timeout agotado, objetivo original todavía visible.
        - UNKNOWN_ERROR : timeout agotado, pantalla no reconocida.

        Args:
            pre_action_frame: Frame BGR capturado justo antes del tap.

        Returns:
            ActionResult correspondiente al resultado observado.
        """
        wait_duration = random.uniform(self._cooldown_min, self._cooldown_max)
        deadline = time.time() + min(wait_duration, _COOLDOWN_TIMEOUT)
        hard_deadline = time.time() + _COOLDOWN_TIMEOUT

        self._logger.debug(
            "Cooldown iniciado — espera=%.2fs timeout_max=%.1fs",
            wait_duration, _COOLDOWN_TIMEOUT,
        )

        while time.time() < hard_deadline:
            time.sleep(_COOLDOWN_SAMPLE_INTERVAL)
            current_frame = self._capture_frame()

            diff_mean: float = float(
                np.mean(cv2.absdiff(pre_action_frame, current_frame))
            )

            if diff_mean > _VISUAL_CHANGE_THRESHOLD:
                self._logger.info(
                    "Cambio visual confirmado (diff=%.2f) — SUCCESS", diff_mean
                )
                return ActionResult.SUCCESS

            # Pasado el cooldown aleatorio seguimos observando hasta hard_deadline
            if time.time() > deadline:
                self._logger.debug("Cooldown aleatorio agotado — observando hasta timeout")

        # Timeout duro alcanzado — determinar LAG vs ERROR
        post_timeout_frame = self._capture_frame()
        still_has_target = bool(self._best_detection(post_timeout_frame))

        if still_has_target:
            self._logger.warning(
                "Timeout (%.1fs) — objetivo original visible → LAG_TIMEOUT",
                _COOLDOWN_TIMEOUT,
            )
            return ActionResult.LAG_TIMEOUT
        else:
            self._logger.error(
                "Timeout (%.1fs) — pantalla no reconocida → UNKNOWN_ERROR",
                _COOLDOWN_TIMEOUT,
            )
            return ActionResult.UNKNOWN_ERROR

    def _handle_resolution(
        self,
        result: ActionResult,
        pre_action_frame: np.ndarray,
        retry_count: int,
    ) -> None:
        """Transiciona el estado de la máquina según el ActionResult.

        Args:
            result: Resultado devuelto por _wait_for_resolution.
            pre_action_frame: Frame antes del tap (no usado aquí, disponible para extensión).
            retry_count: Número de reintentos ya realizados en este ciclo.
        """
        if result == ActionResult.SUCCESS:
            self.state = BotState.SCANNING
            self._logger.info("Estado → SCANNING")

        elif result == ActionResult.LAG_TIMEOUT:
            if retry_count < _MAX_RETRIES:
                self.state = BotState.RETRYING
                self._logger.warning(
                    "Estado → RETRYING (intento %d/%d)", retry_count + 1, _MAX_RETRIES
                )
            else:
                self.state = BotState.ERROR
                self._logger.error(
                    "Reintentos agotados (%d/%d) → Estado ERROR",
                    retry_count, _MAX_RETRIES,
                )

        elif result == ActionResult.UNKNOWN_ERROR:
            self.state = BotState.ERROR
            self._logger.error("Estado → ERROR (pantalla inesperada)")

    # ------------------------------------------------------------------
    # Helpers internos
    # ------------------------------------------------------------------

    def _best_detection(self, frame: np.ndarray) -> dict | None:
        """Devuelve la detección de mayor confianza por encima del threshold, o None."""
        detections = self._detector.detect(frame)
        valid = [d for d in detections if d.get("confidence", 0.0) >= self._confidence_threshold]
        return max(valid, key=lambda d: d["confidence"]) if valid else None

    @staticmethod
    def _bbox_center(bbox: list[int]) -> tuple[int, int]:
        """Calcula el centro de un bounding box [x1, y1, x2, y2]."""
        x1, y1, x2, y2 = bbox
        return int((x1 + x2) / 2), int((y1 + y2) / 2)

    def _capture_frame(self) -> np.ndarray:
        """Captura el frame actual via src.vision.capture.ScreenCapture."""
        return self._capture.grab()

    def _detect(self, frame: np.ndarray) -> list[dict]:
        """Ejecuta inferencia YOLO via src.vision.detector.Detector."""
        return self._detector.detect(frame)

    # ------------------------------------------------------------------
    # Ciclo de vida
    # ------------------------------------------------------------------

    def stop(self) -> None:
        """Detiene el bucle en la próxima iteración."""
        self.running = False
        self.state = BotState.STOPPED
        self._logger.info("BotCore: señal de parada recibida")
