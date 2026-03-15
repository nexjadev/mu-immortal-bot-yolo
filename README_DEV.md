# README para Desarrolladores — mu-immortal-bot-yolo

Guia tecnica dirigida a quien se incorpora al proyecto. Explica la arquitectura, la maquina de estados, como extender el sistema y como interpretar la configuracion global.

---

## 1. Arquitectura del Sistema

El sistema sigue el principio de **Separacion de Responsabilidades (SoC)** estricto. Hay tres dominios funcionales, cada uno con una frontera clara, mas una capa de infraestructura transversal y utilidades de desarrollo.

### Dominios y sus contratos

**`src/vision/` — solo observa**

Captura frames del emulador y ejecuta inferencia YOLO. No sabe que es ADB, no conoce los estados del bot, no toma decisiones. Su unica salida es un array NumPy BGR (`capture.py`) o una lista de detecciones normalizadas (`detector.py`).

**`src/action/` — solo actua**

Traduce coordenadas de pantalla en comandos ADB humanizados. No tiene acceso a frames ni al estado de la maquina. Recibe `(x, y)` y emite un `shell input swipe` con jitter gaussiano aplicado por `humanizer.py`. Ignora por completo lo que ocurre antes o despues del gesto.

**`src/engine/` — el cerebro**

Orquesta el ciclo percepcion -> decision -> accion -> cooldown. `bot_core.py` consume los servicios de `vision/` y `action/` a traves de sus interfaces publicas (`grab()`, `detect()`, `human_tap()`). Nunca captura pantalla directamente ni construye comandos ADB. `states.py` define los contratos de estado y resultado como enumeraciones puras, sin comportamiento.

**`utils/` — infraestructura transversal**

Logging con rotacion de archivos (`logger.py`) y kill-switch por teclado en hilo daemon (`kill_switch.py`). No contiene logica de negocio. Cualquier modulo del sistema puede importar desde aqui sin crear dependencias circulares.

**`tools/` — utilidades de desarrollo**

Scripts auxiliares que se ejecutan de forma independiente durante el desarrollo, nunca en produccion. `data_collector.py` abre un stream en vivo del emulador y permite guardar frames como JPEG con marca de tiempo para construir el dataset de entrenamiento YOLO.

### Diagrama ASCII del flujo de datos

```
 ┌─────────────────────────────────────────────────────────────────┐
 │                        main.py                                  │
 │   (inicializa logging, config, kill-switch, lanza BotCore)      │
 └───────────────────────────┬─────────────────────────────────────┘
                             │ instancia y llama a .run()
                             v
 ┌─────────────────────────────────────────────────────────────────┐
 │                   src/engine/bot_core.py                        │
 │   Maquina de estados: SCANNING / COOLDOWN / RETRYING / ERROR    │
 │                                                                 │
 │   percepcion              decision              accion          │
 │   _capture_frame()  -->   _best_detection()  -->  human_tap()  │
 │        |                       |                      |        │
 └────────┼───────────────────────┼──────────────────────┼────────┘
          │                       │                      │
          v                       v                      v
 ┌─────────────────┐   ┌──────────────────────┐  ┌──────────────────────┐
 │ src/vision/     │   │ src/engine/states.py │  │ src/action/          │
 │ capture.py      │   │ BotState (enum)      │  │ adb_controller.py    │
 │   mss -> BGR    │   │ ActionResult (enum)  │  │   subprocess + ADB   │
 │                 │   └──────────────────────┘  │                      │
 │ detector.py     │                             │ humanizer.py         │
 │   YOLO -> dicts │                             │   gauss + jitter     │
 └─────────────────┘                             └──────────────────────┘
          ^                                                ^
          └──────── sin conocimiento mutuo ────────────────┘

 ┌─────────────────────────────────────────────────────────────────┐
 │                         utils/                                  │
 │   logger.py (RotatingFileHandler)   kill_switch.py (daemon)    │
 │   Disponible para todos los modulos sin dependencias cruzadas   │
 └─────────────────────────────────────────────────────────────────┘

 ┌─────────────────────────────────────────────────────────────────┐
 │                         tools/                                  │
 │   data_collector.py  — solo se ejecuta manualmente             │
 │   Captura frames para el dataset. No importa src/engine ni     │
 │   src/action. Accede a config.json directamente.               │
 └─────────────────────────────────────────────────────────────────┘
```

---

## 2. Estructura de Directorios

```
mu-immortal-bot-yolo/
│
├── config.json                  # Fuente unica de verdad para toda configuracion
├── main.py                      # Punto de entrada: inicializa y lanza BotCore
├── requirements.txt             # Dependencias Python del proyecto
├── plan_implementacion.md       # Documento de planificacion arquitectonica
│
├── src/
│   ├── engine/
│   │   ├── __init__.py
│   │   ├── bot_core.py          # Maquina de estados y bucle principal percepcion-accion
│   │   └── states.py            # Enumeraciones BotState y ActionResult (contratos puros)
│   │
│   ├── vision/
│   │   ├── __init__.py
│   │   ├── capture.py           # ScreenCapture: captura de pantalla via mss -> BGR NumPy
│   │   └── detector.py          # Detector: inferencia YOLOv8/v10, devuelve lista de dicts
│   │
│   └── action/
│       ├── __init__.py
│       ├── adb_controller.py    # ADBController: comandos ADB humanizados via subprocess
│       └── humanizer.py         # Funciones matematicas de ruido gaussiano y jitter temporal
│
├── utils/
│   ├── __init__.py
│   ├── logger.py                # setup_logger: consola + RotatingFileHandler (5 MB, 3 backups)
│   └── kill_switch.py           # KillSwitch: escucha tecla maestra en hilo daemon
│
├── tools/
│   └── data_collector.py        # Recoleccion manual de frames para dataset de entrenamiento
│                                # Uso: python tools/data_collector.py
│                                # Teclas: k = guardar frame, q = salir
│
├── models/
│   └── .gitkeep                 # Aqui va el archivo best.pt entrenado con YOLO
│
├── data/
│   ├── raw/                     # Frames capturados por data_collector.py (sin etiquetar)
│   └── dataset/                 # Dataset etiquetado listo para entrenamiento YOLO
│
└── logs/
    └── .gitkeep                 # bot.log se escribe aqui en tiempo de ejecucion
```

---

## 3. La Maquina de Estados y el Cooldown

### Los 5 estados (`src/engine/states.py`)

| Estado | Descripcion |
|---|---|
| `SCANNING` | El bot busca activamente el objetivo principal en pantalla mediante YOLO. Estado de reposo entre acciones. |
| `COOLDOWN` | Se ha enviado un tap. El bot bloquea nuevas acciones y observa la pantalla para confirmar el resultado. |
| `RETRYING` | El cooldown agoto su tiempo sin cambio visual, pero el objetivo sigue visible (posible lag de red/dispositivo). Se reintenta el tap una vez. |
| `ERROR` | Estado inesperado: ni el objetivo original ni el indicador de exito son visibles tras el timeout. El bot se pausa y espera intervencion manual. |
| `STOPPED` | Estado terminal. El bot fue detenido por kill-switch, SIGINT o llamada explicita a `stop()`. |

### Diagrama de transiciones

```
                   ┌─────────────────────────────────┐
                   │                                 │
         ┌─────────v─────────┐           deteccion   │ SUCCESS
         │     SCANNING      │─────────────────────► │
         │  (estado inicial) │                       │
         └───────────────────┘       ┌───────────────┴──────┐
                   ^                 │       COOLDOWN        │
                   │                 │  (observacion visual) │
              SUCCESS                └───────────┬──────────┘
         (obj. desaparece)                        │
                   │                    LAG_TIMEOUT (retry < MAX)
                   │                              │
         ┌─────────┴─────────┐                   v
         │     RETRYING      │─────► COOLDOWN (reintento)
         │  (reintenta tap)  │
         └─────────┬─────────┘
                   │
          LAG_TIMEOUT (retry >= MAX)
          o UNKNOWN_ERROR
                   │
                   v
         ┌─────────────────────┐
         │        ERROR        │──── kill-switch / Ctrl+C ──► STOPPED
         │  (pausa, espera     │
         │   intervencion)     │
         └─────────────────────┘

    kill-switch / Ctrl+C desde CUALQUIER estado ──────────────► STOPPED
```

### Los 3 caminos de resolucion post-accion

Implementados en `_wait_for_resolution()` dentro de `bot_core.py`:

**SUCCESS** — Se detecta un cambio visual (`cv2.absdiff` + `np.mean` > 8.0) antes de que expire el timeout de 10 segundos. El bot transiciona a `SCANNING` para buscar el siguiente objetivo.

**LAG_TIMEOUT** — El timeout duro de 10 segundos expira y el objetivo original sigue siendo detectable en pantalla. Esto indica que el tap no tuvo efecto (lag, misclick). Si `retry_count < _MAX_RETRIES` (actualmente 1), transiciona a `RETRYING`; si ya se agotaron los reintentos, transiciona a `ERROR`.

**UNKNOWN_ERROR** — El timeout duro expira y la pantalla no muestra ni el objetivo ni el indicador de exito esperado. La pantalla esta en un estado no reconocido. Transiciona directamente a `ERROR`.

### Por que `time.time()` en lugar de `time.sleep()` fijo

Un `time.sleep(10)` bloquearia el hilo durante 10 segundos exactos, impidiendo cualquier reaccion ante un cambio visual temprano. El cooldown activo usa `time.time()` para implementar un bucle de muestreo: cada 0.1 segundos (`_COOLDOWN_SAMPLE_INTERVAL`) captura un nuevo frame y calcula la diferencia visual. Si el cambio se confirma en el segundo 0.3, el bot reacciona inmediatamente en lugar de esperar 9.7 segundos mas.

Adicionalmente, el cooldown tiene dos horizontes de tiempo:

- **`deadline`** aleatorio entre `cooldown_min_seconds` (0.5 s) y `cooldown_max_seconds` (2.0 s): introduce variabilidad en el ritmo de acciones para imitar comportamiento humano.
- **`hard_deadline`** fijo en `_COOLDOWN_TIMEOUT` (10.0 s): limite absoluto de seguridad para no quedar bloqueado indefinidamente ante pantallas de carga lentas.

### Como `cv2.absdiff` + `np.mean` detecta cambio visual

```python
diff_mean = float(np.mean(cv2.absdiff(pre_action_frame, current_frame)))
```

`cv2.absdiff` calcula el valor absoluto de la diferencia pixel a pixel entre dos frames BGR. El resultado es una imagen donde los pixeles que no cambiaron valen 0 y los que cambiaron tienen un valor proporcional a la magnitud del cambio. `np.mean` colapsa esa imagen a un unico escalar: la diferencia media en todos los canales y posiciones.

Un valor de 8.0 (`_VISUAL_CHANGE_THRESHOLD`) equivale a un cambio promedio de 8 niveles de intensidad por pixel (en una escala de 0-255). En la practica, una transicion de pantalla real (elemento que aparece, animacion, cambio de UI) produce valores de 20-100. Ruido de compresion de video del emulador produce valores de 1-3, por debajo del umbral.

### Parametros clave

| Constante | Valor | Ubicacion | Efecto si se aumenta |
|---|---|---|---|
| `_VISUAL_CHANGE_THRESHOLD` | `8.0` | `bot_core.py` | Menos falsos positivos, pero requiere cambios visuales mas grandes |
| `_COOLDOWN_TIMEOUT` | `10.0 s` | `bot_core.py` | Mas tolerancia al lag antes de declarar error |
| `_COOLDOWN_SAMPLE_INTERVAL` | `0.1 s` | `bot_core.py` | Menor frecuencia de muestreo, menor uso de CPU |
| `_MAX_RETRIES` | `1` | `bot_core.py` | Mas reintentos ante LAG_TIMEOUT antes de ERROR |
| `_IDLE_SLEEP` | `0.05 s` | `bot_core.py` | Menor uso de CPU cuando no hay detecciones |

---

## 4. Guia para Escalar: Anadir un Nuevo Estado

A continuacion se describe como anadir un estado `IN_MENU` que maneja un menu del juego que aparece de forma inesperada y bloquea el flujo normal. El patron es identico para cualquier otro estado nuevo.

### Paso 1: Anadir la constante en `states.py`

Abre `src/engine/states.py` y agrega la nueva entrada a la enumeracion `BotState`. Coloca el estado nuevo junto a los estados relacionados semanticamente y documenta su proposito:

```python
class BotState(Enum):
    """Estados posibles del bot durante su ejecucion."""

    SCANNING = auto()
    """Escaneo activo: buscando el objetivo principal en pantalla."""

    COOLDOWN = auto()
    """Accion enviada: esperando confirmacion visual del resultado."""

    RETRYING = auto()
    """Timeout de cooldown sin cambio visual: reintentando la accion (lag)."""

    IN_MENU = auto()
    """Menu del juego activo: esperando que el menu se cierre o cerrarlo
    programaticamente antes de retomar el escaneo."""

    ERROR = auto()
    """Estado desconocido: ni el objetivo original ni el indicador de exito
    estan visibles. El bot se detiene a esperar intervencion."""

    STOPPED = auto()
    """Bot detenido manualmente o por kill-switch."""
```

### Paso 2: Anadir la transicion en `bot_core.py`

En el metodo `run()`, el bloque `while self.running` evalua el estado actual con una cadena de `if/elif`. Agrega la rama para `IN_MENU` antes de la rama de `ERROR`, de modo que el orden de evaluacion sea logico:

```python
elif self.state == BotState.IN_MENU:
    self._handle_menu()
```

Tambien necesitas anadir la transicion que lleva al nuevo estado. Por ejemplo, si el estado `ERROR` detecta un menu en lugar de un error real, puedes redirigir:

```python
elif self.state == BotState.ERROR:
    # Comprobar si lo que se ve es un menu conocido
    frame = self._capture_frame()
    if self._is_menu_visible(frame):
        self.state = BotState.IN_MENU
        self._logger.info("Menu detectado desde ERROR -> IN_MENU")
    else:
        self._logger.error(
            "Estado ERROR: pantalla inesperada. Bot pausado. "
            "Presiona Ctrl+C o el kill-switch para detener."
        )
        time.sleep(2.0)
```

### Paso 3: Implementar la logica del nuevo estado

Agrega un metodo privado en `BotCore` que encapsule toda la logica de `IN_MENU`. La responsabilidad de este metodo es unica: resolver el menu y transicionar al estado correcto al terminar.

```python
def _handle_menu(self) -> None:
    """Detecta y cierra el menu del juego.

    Intenta cerrar el menu pulsando el boton de retroceso de Android.
    Si el menu desaparece, transiciona a SCANNING.
    Si despues de 5 intentos el menu persiste, transiciona a ERROR.
    """
    MAX_MENU_RETRIES = 5
    for attempt in range(MAX_MENU_RETRIES):
        self._logger.info("IN_MENU: cerrando menu (intento %d/%d)", attempt + 1, MAX_MENU_RETRIES)
        # Enviar tecla BACK de Android via ADB
        # (la implementacion de press_back pertenece a ADBController)
        self.controller.press_back()
        time.sleep(0.5)

        frame = self._capture_frame()
        if not self._is_menu_visible(frame):
            self._logger.info("Menu cerrado — Estado -> SCANNING")
            self.state = BotState.SCANNING
            return

    self._logger.error("No se pudo cerrar el menu tras %d intentos -> ERROR", MAX_MENU_RETRIES)
    self.state = BotState.ERROR

def _is_menu_visible(self, frame) -> bool:
    """Devuelve True si el detector reconoce elementos de menu en pantalla."""
    menu_detections = self._detector.detect_classes(frame, class_names=["menu_cerrar", "menu_fondo"])
    return len(menu_detections) > 0
```

### Paso 4: Verificar que `stop()` siga siendo alcanzable

El metodo `stop()` establece `self.running = False` y `self.state = BotState.STOPPED`. El bucle `while self.running` terminara en la proxima iteracion independientemente del estado actual. Sin embargo, si tu nuevo estado bloquea el hilo con un `time.sleep()` largo, el kill-switch tardara en tener efecto.

Regla: cualquier `time.sleep()` dentro de un metodo de estado nuevo debe usar valores cortos (< 1 s) o, si necesitas esperar periodos largos, hacerlo en un bucle que compruebe `self.running`:

```python
# Correcto: el kill-switch tarda maximo 0.5 s en tener efecto
for _ in range(10):           # 10 x 0.5s = 5s maximo
    if not self.running:
        return
    time.sleep(0.5)
    # ... comprobacion de condicion de salida ...

# Incorrecto: bloquea el hilo 5 segundos, kill-switch no responde
time.sleep(5.0)
```

La llamada a `ks.stop()` y `bot.stop()` desde `main.py` (via SIGINT o kill-switch) siempre es el mecanismo de parada. No es necesario que el nuevo estado maneje `STOPPED` explicitamente: el bucle principal lo gestiona.

---

## 5. Configuracion Global (`config.json`)

`config.json` es la fuente unica de verdad para toda configuracion del sistema. Ningun modulo hardcodea valores que puedan variar entre entornos: todos leen desde este archivo a traves del diccionario `cfg` que `main.py` carga al inicio.

### Seccion `emulator`

```json
"emulator": {
  "_description": "Configuracion del emulador Android objetivo",
  "resolution_width": 1280,
  "resolution_height": 720
}
```

Define la resolucion de captura de pantalla. `ScreenCapture` usa estos valores para construir la region que pasa a `mss`. Si cambias la resolucion del emulador (por ejemplo a 1920x1080), actualiza estos valores; de lo contrario los frames tendran dimensiones incorrectas y las coordenadas del bounding box estaran desplazadas.

Tambien acepta una seccion opcional `capture` con `top`, `left`, `width`, `height` y `monitor_index` para capturar solo una subregion de la pantalla o elegir un monitor especifico en configuraciones multi-monitor.

### Seccion `yolo`

```json
"yolo": {
  "_description": "Configuracion del modelo de deteccion YOLO",
  "confidence_threshold": 0.8,
  "model_path": "models/best.pt"
}
```

`confidence_threshold` es el umbral minimo de confianza que una deteccion debe superar para ser considerada valida. Es el parametro mas sensible del sistema:

- **Valor alto (> 0.8):** Alta precision, bajo recall. El bot ignora detecciones ambiguas, lo que reduce falsos positivos (clics en elementos equivocados) pero puede perder el objetivo si esta parcialmente ocluido o en angulo.
- **Valor bajo (< 0.6):** Alta recall, baja precision. El bot detecta mas objetivos, incluidos falsos positivos. Util durante debugging para ver que detecta el modelo, pero no recomendado en produccion.
- **Rango recomendado para produccion:** 0.75 - 0.85.

`model_path` es relativo a la raiz del proyecto. Si entrenas una nueva version del modelo, cambia esta ruta para apuntar al nuevo `.pt` sin modificar ningun otro archivo.

### Seccion `action`

```json
"action": {
  "_description": "Configuracion de temporizado para acciones del bot",
  "cooldown_min_seconds": 0.5,
  "cooldown_max_seconds": 2.0
}
```

`cooldown_min_seconds` y `cooldown_max_seconds` definen el rango del cooldown aleatorio entre acciones. En cada ciclo, `bot_core.py` genera `random.uniform(min, max)` para determinar la duracion del cooldown visible antes de empezar a monitorear el timeout duro.

Son **deliberadamente aleatorios** por dos razones:

1. **Evasion de deteccion:** Un bot que siempre espera exactamente 1.5 segundos entre acciones es trivialmente detectable por sistemas Anti-Cheat que analizan la distribucion de tiempos. La variabilidad imita la varianza natural del tiempo de reaccion humano.
2. **Tolerancia a lag variable:** Un cooldown fijo que funciona bien en una conexion rapida puede ser insuficiente en una conexion lenta. El rango proporciona margen sin necesidad de reconfigurar.

### Seccion `logging`

```json
"logging": {
  "_description": "Configuracion del sistema de logs",
  "log_dir": "logs",
  "level": "INFO"
}
```

`log_dir` especifica el directorio donde se escribe `bot.log`. El logger usa `RotatingFileHandler` con un maximo de 5 MB por archivo y 3 backups (`bot.log`, `bot.log.1`, `bot.log.2`, `bot.log.3`).

Niveles recomendados:

- **Produccion:** `INFO` — registra detecciones, transiciones de estado, errores y eventos del kill-switch. Suficiente para auditar sesiones largas sin saturar el disco.
- **Debugging de vision:** `DEBUG` — ademas de lo anterior, registra cada frame capturado, el resultado de `cv2.absdiff`, las detecciones individuales y los parametros exactos de cada tap ADB. Genera un volumen alto de logs; usar solo en sesiones cortas de diagnostico.
- **Silencioso:** `WARNING` — solo errores y advertencias. Util si el disco es limitado o si se ejecuta el bot en segundo plano durante mucho tiempo.

### Seccion `kill_switch`

```json
"kill_switch": {
  "_description": "Tecla maestra para detencion de emergencia del bot",
  "key": "F10"
}
```

`key` es el nombre de la tecla que escucha `KillSwitch` en un hilo daemon. Al presionarla, se llama a `bot.stop()` y luego `sys.exit(0)`, terminando el proceso limpiamente.

Para cambiarla, modifica el valor de `key` usando cualquier nombre de tecla reconocido por la libreria `keyboard` (ejemplos: `"F10"`, `"end"`, `"ctrl+shift+k"`, `"esc"`). No es necesario reiniciar nada mas: `main.py` lee este valor al inicio y lo pasa a `kill_switch_from_config()`.

El kill-switch funciona aunque la ventana del bot no tenga foco porque usa la libreria `keyboard` (que opera a nivel de sistema operativo) en lugar de `cv2.waitKey` (que requiere que una ventana OpenCV este activa).

### Tabla de referencia rapida

| Parametro | Seccion | Valor actual | Rango recomendado | Notas |
|---|---|---|---|---|
| `resolution_width` | `emulator` | `1280` | Resolucion real del emulador | Debe coincidir con la resolucion configurada en el emulador |
| `resolution_height` | `emulator` | `720` | Resolucion real del emulador | Debe coincidir con la resolucion configurada en el emulador |
| `confidence_threshold` | `yolo` | `0.8` | `0.65` - `0.90` | Bajar para debug, subir para reducir falsos positivos |
| `model_path` | `yolo` | `models/best.pt` | Ruta valida a archivo `.pt` | Relativa a la raiz del proyecto |
| `cooldown_min_seconds` | `action` | `0.5` | `0.3` - `1.0` | Debe ser menor que `cooldown_max_seconds` |
| `cooldown_max_seconds` | `action` | `2.0` | `1.0` - `4.0` | Techo del intervalo aleatorio entre acciones |
| `log_dir` | `logging` | `logs` | Cualquier directorio escribible | Se crea automaticamente si no existe |
| `level` | `logging` | `INFO` | `DEBUG` / `INFO` / `WARNING` | `DEBUG` solo para sesiones cortas de diagnostico |
| `key` | `kill_switch` | `F10` | Cualquier tecla valida para `keyboard` | Ejemplos: `"end"`, `"esc"`, `"ctrl+shift+k"` |
