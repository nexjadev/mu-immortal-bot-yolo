---
name: Capa de acción del bot — humanizer y ADBController
description: Diseño y decisiones de implementación del módulo src/action/ (humanizer.py y adb_controller.py)
type: project
---

El módulo `src/action/` contiene la capa de interacción ADB del bot.

## Decisiones de diseño confirmadas

- `humanize_point` usa distribución gaussiana (std = radius/2), no uniforme, para concentrar clics cerca del centro del elemento.
- `human_tap` usa `input swipe X Y X Y DURATION` (no `input tap`) para controlar la duración del contacto y evadir heurísticas Anti-Cheat que detectan taps instantáneos.
- Duración del tap base: 1 ms con jitter ±1 ms (rango 1–2 ms).
- Duración del swipe: configurable, default 300 ms con jitter ±20 ms.
- Micro-pausa post-acción: `random.uniform(0.01, 0.05)` segundos.
- El serial ADB se lee de `config.json["adb"]["device_serial"]`; la clave no existe aún en config.json (v1.0.0) — el código la maneja con `.get()` silencioso.
- `is_connected()` usa solo el prefijo base `["adb"]`, no el serial, para un chequeo global de dispositivos.

**Why:** Evitar patrones determinísticos que Anti-Cheat detectaría como bot.

**How to apply:** Al agregar nuevos métodos de interacción, siempre envolver coordenadas en `humanize_point` y duraciones en `humanize_duration`. Nunca usar `input tap` directamente.
