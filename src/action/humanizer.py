"""
humanizer.py — Funciones matemáticas para humanizar coordenadas y tiempos.

Aplica ruido gaussiano y varianza controlada a coordenadas y duraciones
para que las interacciones automatizadas imiten el comportamiento humano
y eviten la detección por heurísticas de Anti-Cheat.
"""

import math
import random


def humanize_point(x: int, y: int, radius: int = 6) -> tuple[int, int]:
    """Desplaza (x, y) un offset aleatorio dentro de un círculo de radio `radius` px.

    Usa distribución gaussiana para que los clics se concentren cerca del centro
    del elemento objetivo, con menor probabilidad de tocar los bordes.

    Args:
        x: Coordenada horizontal del punto objetivo.
        y: Coordenada vertical del punto objetivo.
        radius: Radio máximo de dispersión en píxeles (default 6).

    Returns:
        Tupla (fx, fy) con las coordenadas finales desplazadas.
    """
    angle = random.uniform(0, 2 * math.pi)
    # Desviación estándar = radius/2 para que ~95% de puntos caigan dentro del radio
    r = abs(random.gauss(0, radius / 2))
    # Clamp al radio máximo para no salir del elemento
    r = min(r, radius)
    fx = int(x + r * math.cos(angle))
    fy = int(y + r * math.sin(angle))
    return fx, fy


def humanize_duration(base_ms: int, jitter_ms: int = 1) -> int:
    """Añade ruido uniforme a una duración base en milisegundos.

    Args:
        base_ms: Duración base en ms.
        jitter_ms: Amplitud del ruido (±jitter_ms). El resultado final
                   estará en el rango [base_ms - jitter_ms, base_ms + jitter_ms].

    Returns:
        Duración final en ms como entero. Mínimo garantizado: 1 ms.
    """
    noise = random.randint(-jitter_ms, jitter_ms)
    return max(1, base_ms + noise)


def random_micro_pause() -> float:
    """Devuelve una pausa aleatoria corta para insertar entre acciones consecutivas.

    Simula la latencia natural del sistema nervioso humano entre micro-gestos.

    Returns:
        Float en segundos dentro del rango [0.01, 0.05].
    """
    return random.uniform(0.01, 0.05)
