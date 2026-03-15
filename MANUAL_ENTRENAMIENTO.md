# 🤖 Manual de Entrenamiento — MU Immortal Bot YOLO

> **Para quién es este manual:** Jugadores familiarizados con MU Immortal que quieren enseñarle al bot a reconocer nuevos elementos visuales del juego. No necesitas ser programador, pero sí saber abrir una terminal y seguir pasos.

Este documento cubre el ciclo completo de entrenamiento, desde capturar pantallazos del emulador hasta tener el bot corriendo con un modelo propio.

---

## Fase 1: Recolección de Datos 📸

### Requisito previo

Antes de ejecutar cualquier comando, asegúrate de que el emulador Android esté **abierto y visible en pantalla**. El script captura lo que hay en la pantalla en tiempo real; si el emulador está minimizado o tapado por otra ventana, las capturas serán inútiles.

### Ejecutar el script

Desde la **raíz del proyecto** (la carpeta `mu-immortal-bot-yolo`), abre una terminal y ejecuta:

```bash
python tools/data_collector.py
```

> 💡 El script resuelve sus propias rutas de forma absoluta, por lo que siempre debe lanzarse desde la raíz del proyecto para que encuentre `config.json` y escriba en `data/raw/` correctamente.

### Qué ocurre al ejecutarse

En cuanto corra, verás aparecer una ventana llamada **"Data Collector"** con un stream en vivo de la región del emulador configurada en `config.json` (por defecto 1280×720, monitor 1, esquina superior izquierda). La consola mostrará algo como:

```
[INFO] Región de captura: {'top': 0, 'left': 0, 'width': 1280, 'height': 720, 'mon': 1}
[INFO] Directorio de salida: ...\data\raw
[INFO] Presiona  k  para guardar un frame.
[INFO] Presiona  q  para salir.
```

### Teclas de control

| Tecla | Acción |
|-------|--------|
| `k` | Guarda el frame actual en `data/raw/` con timestamp. En la consola aparece `[SAVED] ...ruta...` confirmando la escritura. |
| `q` | Cierra la ventana y termina el script de forma limpia. |

> También puedes cerrar la ventana con la `X` — el script lo detecta y sale sin errores. Si prefieres usar el teclado desde la terminal, `Ctrl+C` también funciona.

### Dónde se guardan las imágenes

Cada frame se guarda como JPEG en:

```
data/raw/frame_YYYYMMDD_HHMMSS_mmm.jpg
```

Por ejemplo: `data/raw/frame_20260313_142305_047.jpg` (el sufijo `_047` son milisegundos, así nunca hay colisión de nombres aunque guardes muy rápido).

### Estrategia de captura: cuánto y cuándo capturar

La calidad del modelo depende directamente de la **variedad** de las imágenes, no solo de la cantidad. Algunas guías prácticas:

- **Cantidad mínima recomendada:** ~100–200 imágenes por clase. Con menos de 100 el modelo tendrá dificultades para generalizar; con 200+ los resultados suelen ser sólidos.
- **Momentos del juego a capturar:**
  - Diferentes pantallas: menú principal, mapa del mundo, vista de ciudad, pantalla de batalla.
  - Distintas "horas del día" dentro del juego (si el juego tiene ciclo día/noche, el aspecto visual cambia).
  - Con y sin notificaciones superpuestas (alertas de eventos, pop-ups de recompensas, mensajes del sistema).
  - Con el objetivo en distintas posiciones dentro de la pantalla (centro, bordes, esquinas).
- **Consejo de velocidad:** No hace falta pulsar `k` una sola vez por vez. Navega por el juego con normalidad y ve pulsando `k` cuando aparezca el elemento que quieres etiquetar. No te preocupes por duplicados; en Roboflow podrás descartar los repetidos.

### Cómo saber cuántas imágenes llevas

Sin salir del script, abre otra terminal y ejecuta:

```bash
# Windows
dir data\raw | find /c ".jpg"

# O desde Git Bash / PowerShell
ls data/raw/*.jpg | wc -l
```

Cuando tengas suficientes imágenes para todas las clases que quieres entrenar, pulsa `q` para cerrar el script.

---

## Fase 2: Etiquetado en Roboflow 🏷️

Roboflow es una plataforma web gratuita (con plan básico) que simplifica enormemente el etiquetado y la exportación de datasets para YOLO. No necesitas instalar nada.

### Crear un proyecto

1. Entra en [roboflow.com](https://roboflow.com) y crea una cuenta gratuita.
2. Pulsa **"Create New Project"**.
3. Asigna un nombre descriptivo (ej: `mu-immortal-bot`).
4. En **Project Type** selecciona **"Object Detection"**. ⚠️ No elijas Classification ni Segmentation.
5. Pulsa **"Create Project"**.

### Subir las imágenes

1. Dentro del proyecto, pulsa **"Upload Data"**.
2. Arrastra y suelta toda la carpeta `data/raw/` (o selecciona los archivos `.jpg`).
3. Espera a que termine la subida y pulsa **"Save and Continue"**.

### Reglas de etiquetado de calidad

Un buen etiquetado es más importante que tener muchas imágenes. Sigue estas reglas sin excepción:

1. **Bounding boxes ajustados.** El rectángulo debe abrazar el objeto con 2–3 píxeles de margen, ni más ni menos. Un box demasiado holgado incluye fondo irrelevante; uno demasiado apretado recorta el objeto y confunde al modelo.

2. **Incluye variaciones.** Etiqueta el mismo tipo de objeto en diferentes fondos (ciudad oscura, ciudad brillante, mapa exterior) y en distintos momentos del ciclo día/noche del juego. La variedad es la clave de la robustez.

3. **NO etiquetes objetos parcialmente ocultos.** Si un botón o icono está tapado por una notificación, un pop-up o cualquier elemento de la UI, omítelo. El modelo aprende de lo que ve completo; un objeto a medias lo confunde.

4. **Nombres de clase en minúsculas sin espacios.** Usa guión bajo como separador. Ejemplos correctos: `boton_mapa`, `icono_ciudad`, `barra_vida`, `boton_ataque`. Ejemplos incorrectos: `Botón Mapa`, `ICONO CIUDAD`, `BotonMapa`.

5. **Apunta a al menos el 80% de imágenes etiquetadas antes de exportar.** Las imágenes sin etiquetar que sí contienen el objeto actuarán como "ejemplos sin respuesta" y degradan el entrenamiento. Si una imagen no tiene ningún objeto de interés, puede quedarse sin etiquetar.

### Pre-procesamiento y Aumentos (Opcional pero recomendado) 🛠️

Antes de generar la versión del dataset, Roboflow te permite aplicar transformaciones. Esto ayuda a reducir el tiempo de entrenamiento y mejorar la precisión.

#### 1. Pre-procesamiento (Obligatorio)
- **Resize:** Selecciona **"Stretch to 640x640"**.
  - *¿Por qué?* Tu monitor/emulador captura a 1280x720, pero YOLOv11 está optimizado para 640x640. Al hacerlo aquí, el entrenamiento en Colab será mucho más rápido y el bot consumirá menos CPU/GPU.
- **Auto-Orient:** Déjalo activado para corregir posibles rotaciones de metadatos.

#### 2. Augmentation (Para mejorar el modelo)
Si tienes pocas imágenes (menos de 200), aplica estos aumentos para "crear" variedad artificial:
- **Brightness:** Entre -15% y +15%. (Ayuda si el juego cambia de iluminación).
- **Blur:** Hasta 1.5px. (Ayuda si el bot captura frames en movimiento).
- **Noise:** Hasta 5%. (Hace al modelo más robusto frente a interferencias visuales).

---

### División del dataset recomendada

Roboflow permite configurar el split automáticamente. Usa esta distribución:

| Subconjunto | Porcentaje | Propósito |
|-------------|-----------|-----------|
| `train` | 80% | Imágenes que el modelo ve durante el entrenamiento |
| `valid` | 10% | Validación en cada epoch para medir el progreso |
| `test` | 10% | Evaluación final del modelo ya entrenado |

### Exportar en formato YOLOv11/v8

1. Dentro de tu versión de dataset en Roboflow, pulsa el botón **"Export Dataset"**.
2. En el desplegable de formato, selecciona **"YOLOv11"** (si no aparece, **"YOLOv8"** es totalmente compatible).
3. Selecciona **"download zip to computer"** (o copia el snippet con la API key si prefieres descargarlo directamente desde Colab).
4. Pulsa **"Export"** y guarda el archivo `.zip`. Lo necesitarás en la siguiente fase.

---

## Fase 3: Entrenamiento en Google Colab ☁️

### Por qué usar Google Colab

Entrenar un modelo YOLO requiere una GPU. En tu PC local esto puede ser lento o directamente imposible si no tienes tarjeta NVIDIA. Google Colab ofrece GPUs gratuitas (T4 o L4 según disponibilidad) en el navegador, sin instalar nada y sin configurar drivers CUDA.

Accede en: [colab.research.google.com](https://colab.research.google.com)

> 💡 Antes de empezar, asegúrate de activar la GPU: menú **Entorno de ejecución → Cambiar tipo de entorno de ejecución → T4 GPU → Guardar**.

### Subir el dataset a Colab

Tienes dos opciones:

**Opción A — Subir el zip manualmente:** En el panel izquierdo de Colab, haz clic en el icono de carpeta 📁, luego en el icono de subida y selecciona el `.zip` exportado desde Roboflow. Quedará en `/content/dataset.zip`.

**Opción B — API de Roboflow (más cómodo):** Copia el snippet de código con tu `api_key` desde la página de exportación de Roboflow. Lo encontrarás descomentado en el bloque de código de abajo.

### Bloque de entrenamiento completo

Crea una celda en Colab, pega el siguiente código y ejecútala con `Shift+Enter`:

```python
# Instalar dependencias
!pip install ultralytics

# (Opción A) Descomprimir dataset subido manualmente
import zipfile
with zipfile.ZipFile('/content/dataset.zip', 'r') as z:
    z.extractall('/content/dataset')

# (Opción B) Descargar directo desde Roboflow con API key
# !pip install roboflow

# from roboflow import Roboflow
# rf = Roboflow(api_key="ZJPeHhq0dzE7H7ZKenEn")
# project = rf.workspace("javiervqs-workspace").project("mu-immortal-bot")
# version = project.version(2)
# dataset = version.download("yolov11")

# dataset = project.version(1).download("yolov11")

# Entrenar el modelo
from ultralytics import YOLO

# 💡 USAMOS YOLOv11 NANO (la versión más rápida y moderna)
model = YOLO("yolo11n.pt")
results = model.train(
    data="/content/dataset/data.yaml",
    epochs=50,
    imgsz=640,
    batch=16,
    name="mu_immortal_bot",
    patience=10,
    save=True,
)

print("Entrenamiento completado.")
print(f"Mejor modelo guardado en: {results.save_dir}/weights/best.pt")
```

### Qué significa cada parámetro

| Parámetro | Valor usado | Qué controla |
|-----------|-------------|--------------|
| `epochs` | `50` | Número de pasadas completas sobre el dataset. Más epochs = más aprendizaje, pero también más tiempo y riesgo de sobreajuste. Con `patience=10` el entrenamiento para solo si hay mejora. |
| `imgsz` | `640` | Tamaño al que se reescalan las imágenes antes de pasarlas al modelo. 640 es el estándar de YOLOv11; coincide bien con la resolución 1280×720 del emulador. |
| `batch` | `16` | Cuántas imágenes se procesan a la vez. Si Colab da error de memoria ("Out of Memory"), reduce este valor a `8` o `4`. |
| `patience` | `10` | *Early stopping*: si el modelo no mejora en 10 epochs seguidos, el entrenamiento se detiene solo para ahorrar tiempo y evitar el sobreajuste. |

### ¿Qué versión de YOLO elegir?

Desde que lanzamos este bot, YOLO ha evolucionado. Aquí tienes la comparativa:

| Versión | Recomendación | Razonamiento |
| :--- | :--- | :--- |
| **YOLOv11n** | **RECOMENDADO** | Es el estándar actual (SOTA). Más rápido y ligero. |
| **YOLOv10n** | Alternativa | Muy rápido al no usar NMS, pero a veces falla con objetos muy pequeños. |
| **YOLOv8n** | Estable | Si ya tienes un modelo entrenado en v8, no necesitas cambiarlo obligatoriamente. |

**REGLA DE ORO:** Usa siempre la versión **"n" (Nano)**. Las versiones Medium o Large son demasiado pesadas para un bot que debe reaccionar en milisegundos mientras el emulador consume recursos de tu PC.

### Dónde está el modelo entrenado

Al terminar, Ultralytics guarda los pesos en:

```
runs/detect/mu_immortal_bot/weights/best.pt
```

La ruta completa dentro de Colab será algo como:
`/content/runs/detect/mu_immortal_bot/weights/best.pt`

El `print` al final del bloque te la confirma exacta.

### Descargar `best.pt` a tu PC

En el panel de archivos de Colab navega hasta `runs/detect/mu_immortal_bot/weights/`, haz clic derecho sobre `best.pt` y selecciona **"Descargar"**. El archivo llegará a tu carpeta de descargas habitual.

> ⚠️ Las sesiones de Colab gratuito se borran al cerrar el navegador. Descarga `best.pt` antes de cerrar la pestaña.

---

## Fase 4: Integración con el Bot 🔧

Una vez tienes `best.pt` en tu PC, el proceso de integración son cuatro pasos concretos.

### Paso 1 — Copiar el modelo al proyecto

Mueve o copia `best.pt` a la carpeta `models/` dentro de la raíz del proyecto:

```
mu-immortal-bot-yolo/
└── models/
    └── best.pt   ← aquí
```

### Paso 2 — Verificar `config.json`

Abre `config.json` en la raíz del proyecto y confirma que la sección `yolo` apunta al archivo correcto:

```json
"yolo": {
  "model_path": "models/best.pt",
  "confidence_threshold": 0.8
}
```

Si el archivo ya tiene esos valores (que son los valores por defecto del proyecto), no necesitas cambiar nada. Solo actualiza `model_path` si decidiste guardar el modelo con otro nombre o en otra subcarpeta.

### Paso 3 — Ajustar `confidence_threshold`

El umbral de confianza (`0.8` por defecto) controla qué tan seguro debe estar el modelo antes de considerar que detectó algo. Ajústalo según lo que observes al probar el bot:

| Síntoma | Ajuste |
|---------|--------|
| El bot hace clics en lugares incorrectos (falsos positivos) | **Sube** el threshold → ej: `0.85` |
| El bot no detecta el objetivo aunque está claramente visible | **Baja** el threshold → ej: `0.70` |

**Rango recomendado:** entre `0.65` y `0.90`. Por debajo de `0.65` el modelo generará demasiado ruido; por encima de `0.90` es probable que ignore detecciones válidas.

### Paso 4 — Verificar que el modelo carga correctamente

Antes de lanzar el bot completo, conviene hacer una prueba rápida en una terminal para confirmar que `Detector` encuentra el modelo y lo carga sin errores. Abre una terminal en la raíz del proyecto y ejecuta:

```python
python -c "
import json
from src.vision.detector import Detector

with open('config.json', 'r', encoding='utf-8') as f:
    config = json.load(f)

det = Detector(config)
print('Modelo cargado OK. Clases:', det.class_names)
"
```

Si ves `Modelo cargado OK. Clases: [...]` con los nombres que etiquetaste en Roboflow, todo está en orden. Si obtienes `FileNotFoundError`, comprueba que `best.pt` está realmente en `models/` y que `model_path` en `config.json` es exactamente `"models/best.pt"`.

### Paso 5 — Ejecutar el bot

```bash
python main.py
```

> 💡 Recuerda que la tecla de parada de emergencia está configurada en `config.json` como `kill_switch.key: "F10"`. Mantén el dedo cerca durante las primeras pruebas.

---

## Problemas Comunes 🛠️

| Síntoma | Causa probable | Solución |
|---------|---------------|----------|
| `[WARN] config.json no encontrado` al ejecutar `data_collector.py` | El script se ejecutó desde una subcarpeta en lugar de la raíz del proyecto | Ejecutar siempre desde `mu-immortal-bot-yolo/`: `python tools/data_collector.py` |
| La ventana "Data Collector" se abre pero muestra pantalla negra | El emulador está minimizado, en otra pantalla, o la región en `config.json` no apunta al emulador | Asegurarse de que el emulador es visible; revisar los valores `capture.top/left/width/height` en `config.json` |
| `cv2.imwrite falló` al pulsar `k` | No hay permisos de escritura en `data/raw/` o la ruta no existe | Crear la carpeta manualmente: `mkdir -p data/raw`; verificar permisos |
| Error de memoria en Colab durante el entrenamiento | `batch=16` es demasiado alto para la GPU asignada | Reducir a `batch=8` o `batch=4` en el bloque de entrenamiento |
| `FileNotFoundError: Modelo YOLO no encontrado: models/best.pt` | El archivo `best.pt` no fue copiado a la carpeta `models/` | Copiar `best.pt` a `models/` y verificar que `model_path` en `config.json` es `"models/best.pt"` |
| `ImportError: ultralytics no está instalado` | El paquete no está en el entorno Python local | Ejecutar `pip install ultralytics` en el mismo entorno donde corres el bot |
| El bot detecta el objetivo pero hace clic en coordenadas erróneas | La región de captura en `config.json` no está alineada con la ventana real del emulador | Ajustar `capture.top`, `capture.left`, `capture.width` y `capture.height` para que coincidan exactamente con la posición del emulador en pantalla |
| El modelo tiene buena precisión en Colab pero falla en el bot | Las imágenes de entrenamiento se tomaron con el emulador en una posición o escala diferente | Volver a la Fase 1 y capturar imágenes con el emulador en la misma posición/resolución que usará el bot en producción |
| `best.pt` genera muchos falsos positivos en clases no entrenadas | El modelo detecta objetos que visualmente se parecen a las clases entrenadas | Añadir imágenes negativas (sin el objeto) al dataset y re-entrenar; también subir `confidence_threshold` |

---

> 📌 **Ciclo de mejora continua:** entrenar un modelo de visión es un proceso iterativo. Si el bot comete errores, lo más eficiente es capturar imágenes exactamente de los casos que falla (Fase 1), etiquetarlas (Fase 2), re-entrenar añadiéndolas al dataset existente (Fase 3) e integrar el nuevo `best.pt` (Fase 4). Con cada ciclo el modelo mejora.
