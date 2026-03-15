"""
states.py — Definición de estados y transiciones de la máquina de estados del bot.

El bot nunca ejecuta acciones ciegas: siempre sabe en qué estado está y qué
debe buscar en pantalla para ese estado. Esto evita clics en falso durante
pantallas de carga y permite recuperación ante errores desconocidos.
"""

from enum import Enum, auto


class BotState(Enum):
    """Estados posibles del bot durante su ejecución."""

    SCANNING = auto()
    """Escaneo activo: buscando el objetivo principal en pantalla."""

    COOLDOWN = auto()
    """Acción enviada: esperando confirmación visual del resultado."""

    RETRYING = auto()
    """Timeout de cooldown sin cambio visual: reintentando la acción (lag)."""

    ERROR = auto()
    """Estado desconocido: ni el objetivo original ni el indicador de éxito
    están visibles. El bot se detiene a esperar intervención."""

    STOPPED = auto()
    """Bot detenido manualmente o por kill-switch."""


class ActionResult(Enum):
    """Resultado posible de un ciclo acción → cooldown."""

    SUCCESS = auto()
    """Cambio visual detectado antes de agotar el timeout — acción confirmada."""

    LAG_TIMEOUT = auto()
    """Timeout agotado y el objetivo ORIGINAL sigue visible — posible lag,
    se puede reintentar."""

    UNKNOWN_ERROR = auto()
    """Timeout agotado y la pantalla no muestra ni el objetivo ni el indicador
    de éxito — estado inesperado, requiere intervención."""
