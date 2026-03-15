---
name: project_structure
description: Estructura de directorios y responsabilidades de modulos del proyecto mu-immortal-bot-yolo
type: project
---

Proyecto de bot de automatizacion para juego movil usando vision por computadora (YOLO) y ADB.

**Estructura de modulos y responsabilidades:**

- `src/vision/` — Captura de pantalla y deteccion de objetos (YOLO). NO mezclar con logica de accion.
- `src/action/` — Control ADB y humanizacion de inputs. Responsabilidad exclusiva de interaccion con dispositivo.
- `src/engine/` — Maquina de estados y nucleo del bot. Orquesta vision y accion sin implementar ninguno de los dos.
- `utils/` — Utilidades transversales sin estado de negocio: logger, kill_switch.
- `tools/` — Herramientas de desarrollo/utilidad (ej: data_collector.py).
- `data/raw/`, `data/dataset/` — Datos de entrenamiento. Solo archivos de datos, sin logica.
- `models/` — Pesos del modelo YOLO (best.pt y variantes).
- `logs/` — Salida de logs en ejecucion.
- `config.json` — Fuente unica de verdad para toda configuracion del sistema.

**Contratos de integracion establecidos:**

- `BotCore` (src/engine/bot_core.py) instancia directamente `ScreenCapture`, `Detector` y `ADBController` en su constructor. Los metodos internos `_capture_frame()` y `_detect()` son wrappers que delegan en esas instancias. No usa Template Method ni stubs.
- `main.py` (raiz) es el unico punto de entrada. Responsabilidad: inicializar logging, cargar config.json, instanciar BotCore, registrar SIGINT y kill-switch. No contiene logica de negocio.
- Las claves de cooldown en config.json viven bajo `config["action"]["cooldown_min_seconds"]` y `config["action"]["cooldown_max_seconds"]`. BotCore acepta tambien la seccion `cooldown` con `min_seconds`/`max_seconds` por compatibilidad futura.
- ADBController se instancia dentro de BotCore sin device_serial explicito; lo lee de config.json["adb"]["device_serial"] o usa el primer dispositivo disponible.
- `README_DEV.md` existe en la raiz del proyecto con documentacion tecnica completa: arquitectura, maquina de estados, guia para anadir estados nuevos y referencia de config.json.

**Why:** Separacion estricta entre vision, accion y orquestacion para que cada modulo pueda evolucionar independientemente.

**How to apply:** Cualquier nueva funcionalidad debe clasificarse en uno de estos modulos antes de implementarse. Si no encaja, proponer nuevo modulo con SoC definido.
