# Plan: LLM como Orquestador de Alto Nivel

**Fecha:** 2026-03-14
**Enfoque:** Híbrido — Claude toma decisiones estratégicas, `BotCore` ejecuta acciones rápidas.

---

## 1. Resumen del Enfoque

El bot actual usa una **máquina de estados fija** (`BotCore`): sabe buscar un objeto, tocarlo y validar el resultado. Funciona bien para tareas simples y repetitivas, pero no puede razonar sobre situaciones nuevas ni encadenar múltiples objetivos complejos.

La idea es agregar una **capa de orquestación** por encima:

```
┌─────────────────────────────────────────────────────────┐
│              CAPA DE ORQUESTACIÓN (NUEVA)               │
│                                                         │
│   Claude API  ←──── estado de pantalla (YOLO)           │
│   (cerebro)   ────► decide: qué tarea ejecutar ahora    │
└──────────────────────────┬──────────────────────────────┘
                           │ instrucción de alto nivel
                           ▼
┌─────────────────────────────────────────────────────────┐
│              CAPA DE EJECUCIÓN (EXISTENTE)              │
│                                                         │
│   BotCore / ADBController / Detector / ScreenCapture    │
│   Ejecuta rápido: tap, detectar, esperar                │
└─────────────────────────────────────────────────────────┘
```

Claude **no** controla cada tap individual. Claude decide **qué subtarea** ejecutar, y el bot la ejecuta con su lógica existente (cooldowns, validación visual, reintentos).

---

## 2. Flujo de Ejecución

```
1. main_llm.py arranca
2. Claude recibe el system_prompt con el objetivo global
3. Loop principal:
   a. Claude llama a `get_screen_state()` → YOLO detecta qué hay en pantalla
   b. Claude analiza y decide la siguiente acción de alto nivel
   c. Claude llama a la herramienta correspondiente:
      - `run_task("kill_boss")`      → BotCore ejecuta un ciclo completo de ataque
      - `run_task("navigate_bosses")` → BotCore navega a la pantalla de bosses
      - `wait(seconds)`              → Espera respawn o animación
      - `get_screen_state()`         → Re-verifica el estado antes de actuar
   d. Claude recibe el resultado (éxito / fallo / qué detectó)
   e. Claude decide el siguiente paso hasta completar el objetivo
4. Cuando Claude determina que el objetivo se cumplió → termina
```

---

## 3. Nuevos Archivos a Crear

```
D:\mu-immortal-bot-yolo\
├── src/
│   └── orchestrator/
│       ├── __init__.py
│       ├── llm_brain.py        ← loop de Claude con tool use
│       └── tools.py            ← definición de herramientas para Claude
├── main_llm.py                 ← punto de entrada del modo LLM
└── .env.example                ← ejemplo de variables de entorno (sin valores reales)
```

**Archivos existentes que NO se modifican:** `BotCore`, `Detector`, `ScreenCapture`, `ADBController`, `main.py`.
El modo LLM es completamente independiente del modo actual.

---

## 4. Herramientas que Claude Tendrá Disponibles

### `get_screen_state()`
Captura la pantalla actual y ejecuta inferencia YOLO.
**Retorna:** lista de objetos detectados con clase, confianza y posición.

```python
# Ejemplo de retorno:
{
  "detections": [
    {"class": "boss_enemigo", "confidence": 0.94, "bbox": [210, 180, 390, 310], "center": [300, 245]},
    {"class": "boton_ataque", "confidence": 0.88, "bbox": [810, 417, 896, 516], "center": [853, 466]}
  ],
  "screen_size": {"width": 965, "height": 561},
  "timestamp": "2026-03-14T15:32:01"
}
```

### `run_task(task_name, params={})`
Ejecuta una subtarea completa usando BotCore/ADB.
**Tareas disponibles:**

| `task_name`         | Qué hace                                                        |
|---------------------|-----------------------------------------------------------------|
| `"attack_target"`   | Detecta el objetivo en pantalla y lo ataca con humanización     |
| `"navigate_bosses"` | Busca y toca el botón para ir a la pantalla de bosses           |
| `"tap_at"`          | Tap directo en coordenadas absolutas `{x, y}` (fallback)        |

**Retorna:** `{"success": True/False, "message": "descripción del resultado"}`

### `wait(seconds)`
Pausa la ejecución. Útil para esperar respawns, animaciones o cargas.
**Retorna:** `{"waited": 5.0}`

### `end_session(reason)`
Termina la sesión limpiamente.
**Retorna:** nada — cierra el loop.

---

## 5. System Prompt (Diseño)

```
Eres el controlador estratégico de un bot de juego móvil (MU Immortal).
Tu único canal de percepción es la herramienta get_screen_state().
Tu único canal de acción son las herramientas run_task() y wait().

OBJETIVO ACTUAL: Matar todos los bosses disponibles. Repite hasta que no
quede ningún boss en pantalla.

REGLAS:
1. SIEMPRE verifica el estado de la pantalla antes de tomar una decisión.
2. Si un boss ya fue derrotado (no aparece), pasa al siguiente.
3. Si no ves ningún boss, usa navigate_bosses para ir a la pantalla correcta.
4. Después de atacar, espera a que aparezca el resultado (usa wait si es necesario).
5. Si algo falla dos veces seguidas, llama a get_screen_state() para re-orientarte.
6. Cuando hayas confirmado que no quedan bosses, llama a end_session().

CLASES QUE RECONOCE EL MODELO YOLO:
- "boton_ataque": botón de ataque principal
- "objects": objetos genéricos del juego
```

---

## 6. Arquitectura de `llm_brain.py`

```python
# Pseudocódigo del loop principal

client = anthropic.Anthropic()  # usa ANTHROPIC_API_KEY del entorno
messages = []

# Loop agentico manual (para control total sobre cada iteración)
while True:
    response = client.messages.create(
        model="claude-haiku-4-5",   # rápido y barato para decisiones de juego
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        tools=TOOL_DEFINITIONS,
        messages=messages
    )

    # Agregar respuesta al historial
    messages.append({"role": "assistant", "content": response.content})

    if response.stop_reason == "end_turn":
        break   # Claude terminó su misión

    if response.stop_reason == "tool_use":
        # Ejecutar cada herramienta que Claude solicitó
        tool_results = []
        for block in response.content:
            if block.type == "tool_use":
                result = execute_tool(block.name, block.input)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps(result)
                })
        messages.append({"role": "user", "content": tool_results})
```

---

## 7. Modelo Recomendado

| Modelo | Costo por decisión aprox. | Velocidad | Recomendación |
|---|---|---|---|
| `claude-haiku-4-5` | ~$0.001 | ~0.5s | **Recomendado para producción** |
| `claude-sonnet-4-6` | ~$0.01 | ~1s | Para tareas más complejas |
| `claude-opus-4-6` | ~$0.05 | ~2s | Solo si Haiku falla razonando |

Para matar bosses repetidamente, **Haiku es suficiente**. Claude solo necesita razonar con la lista de detecciones YOLO, no con texto complejo.

---

## 8. Configuración de API Key (Seguridad)

**NUNCA** guardes la API key en `config.json` ni en ningún archivo del proyecto.

### Configuración correcta — variable de entorno:

**Windows (PowerShell, permanente):**
```powershell
[System.Environment]::SetEnvironmentVariable("ANTHROPIC_API_KEY", "sk-ant-...", "User")
```

**Windows (sesión actual):**
```powershell
$env:ANTHROPIC_API_KEY = "sk-ant-..."
```

**`.env` local (con python-dotenv):**
```
# .env  ← este archivo debe estar en .gitignore
ANTHROPIC_API_KEY=sk-ant-...
```

---

## 9. Cambios en `config.json`

Agregar sección para el orquestador LLM:

```json
"llm_orchestrator": {
  "_description": "Configuración del orquestador LLM de alto nivel",
  "enabled": false,
  "model": "claude-haiku-4-5",
  "max_turns": 50,
  "task": "kill_all_bosses",
  "_api_key_note": "NUNCA pongas la API key aquí. Usa la variable de entorno ANTHROPIC_API_KEY"
}
```

---

## 10. Agregar a `.gitignore`

```
.env
*.env
logs/
data/raw/
models/best.pt
```

---

## 11. Pasos de Implementación (Orden)

| # | Paso | Archivo | Dependencias |
|---|------|---------|-------------|
| 1 | Crear estructura de carpetas | `src/orchestrator/` | — |
| 2 | Implementar `tools.py` | `src/orchestrator/tools.py` | `Detector`, `ScreenCapture`, `ADBController` |
| 3 | Implementar `llm_brain.py` | `src/orchestrator/llm_brain.py` | `tools.py`, `anthropic` SDK |
| 4 | Crear punto de entrada | `main_llm.py` | `llm_brain.py`, `config.json` |
| 5 | Actualizar `config.json` | `config.json` | — |
| 6 | Actualizar `.gitignore` | `.gitignore` | — |
| 7 | Instalar dependencia | `requirements.txt` → `anthropic` | — |
| 8 | Configurar API key | Variable de entorno | — |
| 9 | Prueba con `debug_vision.py` | — | Verificar detecciones antes de lanzar LLM |
| 10 | Primera ejecución controlada | `main_llm.py` | Todo lo anterior |

---

## 12. Consideraciones y Riesgos

| Riesgo | Mitigación |
|--------|------------|
| Claude toma decisiones incorrectas por detecciones YOLO erróneas | Bajar el threshold temporalmente para debug; usar `debug_vision.py` primero |
| Loop infinito si Claude no puede completar el objetivo | `max_turns` en config limita el número de iteraciones |
| Costo descontrolado de API | `max_turns: 50` = máximo ~$0.05 por sesión con Haiku |
| Claude llama herramientas que no existen | Definir tools con esquemas estrictos; validar `task_name` en `run_task()` |
| Kill-switch no funciona en modo LLM | `main_llm.py` debe registrar el mismo handler F10 que `main.py` |

---

## 13. Uso Final

```bash
# Modo actual (máquina de estados pura)
python main.py

# Modo nuevo (LLM como cerebro)
python main_llm.py
```

Ambos modos coexisten. El usuario elige cuál usar.
