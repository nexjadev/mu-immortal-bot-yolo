Aquí tienes el plan de desarrollo actualizado. He mantenido la estructura de un MVP (Producto Mínimo Viable) sin código, pero he reestructurado el núcleo para integrar la **arquitectura resiliente** que discutimos: resolución dinámica, prevención de bloqueos por lag (cooldowns), validación visual y gestión de recursos.

---

## Fase 1: Arquitectura y Definición de Estados

Antes de capturar datos, se define cómo "pensará" el script. No será un bucle ciego, sino un sistema consciente de su entorno.

* **Lógica de Coordenadas Relativas:** El sistema calculará la posición de los objetos basándose en **porcentajes** de la ventana del emulador, no en píxeles fijos. Así, si la ventana cambia de tamaño, el script no se rompe.
* **Diseño de la Máquina de Estados:** Definir los "modos" del bot (ej. `Buscando_Mapa`, `En_Viaje`, `En_Ciudad`, `Resolviendo_Error`). El bot solo cargará en memoria las detecciones que importan para su estado actual.

## Fase 2: Recolección Curada y Pipeline de Datos

Crear el flujo de información visual con miras al mantenimiento a largo plazo (evitar el *Model Drift*).

* **Herramienta de Captura en Segundo Plano:** Usar un sistema que guarde imágenes a diferentes resoluciones mientras juegas manualmente.
* **Etiquetado Estratégico:** Marcar los objetos clave usando herramientas como **Roboflow**. Se etiquetará incluyendo variaciones visuales (de día, de noche, con notificaciones superpuestas).
* **Bucle de Reentrenamiento:** Dejar preparada una carpeta donde el bot guardará automáticamente las capturas en las que "dude" (detecciones con baja confianza) para reentrenar el modelo en el futuro.

## Fase 3: Entrenamiento Optimizado (Edge AI)

Generar el "cerebro" del bot priorizando la velocidad y el bajo consumo de recursos.

* **Modelo Ligero:** Utilizar versiones "Nano" de YOLO (como **YOLOv8n** o **YOLOv10n**) diseñadas para procesar video rápido sin saturar la tarjeta gráfica.
* **Entrenamiento en la Nube:** Subir el dataset a **Google Colab** para aprovechar sus GPUs gratuitas y exportar el archivo de pesos (`.pt`) listo para usar en tu PC.

---

## Fase 4: Lógica de Ejecución (Cooldown y Validación Visual)

Esta es la mejora crítica. Aquí detallamos la lógica exacta para evitar que el bot parezca un script enloquecido cuando el juego sufra de lag.

**El flujo de acción será estrictamente de 6 pasos:**

1. **Observación Dinámica:** YOLO escanea la pantalla. (La velocidad de escaneo será dinámica: rápida durante la acción, lenta durante las pantallas de carga para ahorrar CPU).
2. **Detección y Decisión:** Identifica un objetivo (ej. "Botón Mapa") con una confianza superior al 80%.
3. **Acción Humanizada:** Envía la orden mediante **ADB (Android Debug Bridge)**. En lugar de un "clic" matemático, envía un comando táctil que simula un micro-deslizamiento (swipe de 1 milisegundo) en un área ligeramente descentrada del botón.
4. **Bloqueo y Cooldown (Espera Activa):** * *La regla de oro:* Una vez enviada la acción, el bot **desactiva el envío de clics**.
* Inicia un temporizador interno (ej. máximo 10 segundos).


5. **Validación de Cambio de Estado:** * YOLO deja de buscar el "Botón Mapa" y empieza a buscar exclusivamente un **indicador de éxito** (ej. la palabra "Cargando", el icono de la nueva "Ciudad", o que el menú desaparezca).
6. **Resolución (Tres caminos posibles):**
* *Éxito:* Si YOLO detecta el indicador de éxito antes del tiempo límite -> Limpia el temporizador, cambia al siguiente estado (ej. `En_Ciudad`) y retoma el escaneo normal.
* *Fallo por Lag:* Si se acaba el tiempo límite de 10 segundos y YOLO **sigue viendo** el menú original -> Asume que el clic falló o hay lag. Repite el paso 3 (Acción) una vez más.
* *Error Desconocido:* Si se acaba el tiempo y YOLO no ve ni el menú original ni el indicador de éxito -> El juego hizo algo inesperado (una desconexión, un anuncio). El bot entra en estado de `Resolviendo_Error`.



---

## Fase 5: Prevención, Seguridad y Fallbacks

Mecanismos de defensa para proteger tu cuenta y tu PC.

* **Manejo de Emergencias visuales:** Si YOLO detecta objetos clasificados como "Peligro" (como un cartel de "Servidor Desconectado" o un captcha), el bot detiene inmediatamente cualquier acción.
* **Kill-Switch Físico:** Una tecla maestra en el teclado de tu PC que, al presionarse, corta de inmediato el proceso del bot.
* **Archivos de Registro (Logs):** Un bloc de notas que se actualiza en tiempo real diciendo: *"14:02 - Estado: Buscando Mapa. 14:03 - Clic en Mapa. 14:03 - Cooldown iniciado. 14:05 - Éxito visual confirmado"*. Esto es vital para saber en qué falló el bot mientras tú no mirabas.

