<p align="center">
  <img src="images/mbta_logo.png" alt="Logo de la empresa" width="200" />
</p>

# ⏱️ Estimación de ETA - Ruta de Bus Harvard Square - Nubian Station

**Asignatura:** Inteligencia Artificial - Ingeniería en Informática (CRUC - IUA - UNDEF)  
**Docente:** Ing. Hernando Alexis González
**Ciclo Lectivo:** 2026  


## 📋 1. Información General y Modalidad

* **Integrantes:** 
  * Celeste Antonella Badami (`cbadami845@alumnos.iua.edu.ar`)
  * Benjamin Vargas (`bvargas161@alumnos.iua.edu.ar`)
* **Modalidad Elegida:** Grupal (MVP Funcional)
* **Categoría Tecnológica:** Machine Learning Predictivo & Data Engineering


## 🎯 2. Propuesta Formal (Project Charter)

### 2.1. Definición del Problema
* **Descripción funcional:** El transporte público urbano sufre variaciones constantes en los tiempos de viaje debido a factores operativos, congestión vehicular y condiciones climáticas. El objetivo de este proyecto es desarrollar un modelo de Machine Learning capaz de estimar de forma precisa el tiempo estimado de arribo (**ETA**, expresado en segundos) de los autobuses de la ruta *Harvard Square - Nubian Station* hacia sus próximas paradas en la traza, utilizando datos telemétricos en tiempo real e información meteorológica y de tráfico.
* **Modelado del Entorno (PEAS):**
  * **Performance (Medida de rendimiento):** Minimización del error de predicción de tiempo (MAE y RMSE en segundos) y baja latencia de inferencia.
  * **Environment (Entorno):** Red vial urbana de la ruta *Harvard Square - Nubian Station* (dinámico, estocástico, parcialmente observable).
  * **Actuators (Actuadores):** Predicción numérica del tiempo de arribo (`eta_segundos`) expuesta mediante script de inferencia / JSON.
  * **Sensors (Sensores):** Feeds telemétricos GTFS-Realtime (posición GPS, estado del vehículo, ocupación), API de tráfico TomTom (`confidence`, `road_closure`) y API meteorológica (temperatura, precipitación, humedad).

### 2.2. Origen y Naturaleza de los Datos
* **Fuente del Dataset:** Recolección automatizada mediante un bot cosechador que integra datos telemétricos de unidades en circulación (MBTA API), condiciones de tráfico (TomTom API), variables climáticas (OpenMeteo API), y la geometría oficial de paradas de la ruta.
* **Volumen y Estructura:** Dataset tabular (`dataset.csv`) compuesto por registros cronológicos por unidad (`bus_id`) y sentido (`direction_id`: `0` Outbound hacia Harvard, `1` Inbound hacia Nubian Station). Incluye variables espacio-temporales (`date_time`, `latitude`, `longitude`, `distancia_en_traza`), operativas (`current_status`, `occupancy_status`, `current_speed`), de tráfico (`confidence`, `road_closure`) y meteorológicas (`temperature_2m`, `precipitation`, `relative_humidity_2m`, `weather_code`, `is_day`). La variable objetivo construida es `eta_segundos`. Se recolectaron aproximadamente 11500 muestras.
* **Consideraciones de Calidad, Limpieza y Prevención de *Data Leakage*:**
  * **Valores Faltantes:** Las variables críticas de geolocalización, temporalidad y tránsito están completas. Los nulos en variables climáticas se imputan mediante propagación temporal bidireccional (`bfill` seguido de `ffill`). Los registros sin reporte de ocupación (`1.28%` del total) se imputan con la clase mayoritaria (`MANY_SEATS_AVAILABLE = 1`).
  * **Detección y Filtrado de Outliers:** El bot cosechador incluye la bandera `es_desvio` (distancia > 70 metros respecto a la traza oficial). Dado que los desvíos distorsionan la estimación lineal sobre la ruta, se descartan íntegramente todos los viajes (`trip_id`) que hayan registrado al menos un desvío. Asimismo, se corrigen lecturas anómalas de velocidad (`> 90 km/h` o detenciones con delta nulo/negativo).
  * **Prevención de *Data Leakage*:** Se eliminan todas las paradas ya superadas por el vehículo (`distancia_restante_km <= 0.03 km`) y aquellas paradas que quedaron truncadas al finalizar la captura del viaje (sin timestamp real de llegada). Además, se purgan identificadores internos (`trip_id`, `bus_id`), coordenadas crudas y timestamps absolutos antes del entrenamiento. En la v2 se amplió a 52.869 registros.

  **El dataset puede ser descargado desde el siguiente enlace: https://drive.google.com/file/d/1DIEZYtj2x8SuCoXI62Oa1r24dZWkM0zn/view?usp=sharing

### 2.3. Métricas de Éxito y Baseline

* **Baseline Físico (Punto de comparación sin IA):** 
  Se utiliza como referencia la estimación teórica determinista disponible en los datos de entrenamiento( feature: `eta_teorico_actual`), definida cinemáticamente a partir de la relación entre la distancia restante sobre la traza y la velocidad comercial vigente del tramo:

    ETA_baseline = Distancia restante (km) / Velocidad del tramo (km/h) × 3600

  Este cálculo asume un desplazamiento uniforme y continuo hasta la parada de destino, ignorando factores operativos no lineales propios del transporte urbano como detenciones en paradas intermedias, tiempos de ascenso y descenso de pasajeros, semáforos y variaciones horarias de congestión.

* **Métricas de Evaluación y Criterios por Tramo de Distancia:**
  La métrica principal del proyecto es el **Error Absoluto Medio (MAE)** expresado en segundos, ya que ofrece una interpretación directa del desvío temporal sin verse distorsionada de forma desproporcionada por eventos atípicos aislados. Dado que la incertidumbre del tránsito urbano crece proporcionalmente con la distancia recorrida, se establecen objetivos de precisión diferenciados según tres horizontes operativos:

  * **Tramo Cercano (< 1 km) — Objetivo ideal: MAE < 45–60 segundos:** Cuando el colectivo está próximo a la parada, el pasajero ya se encuentra esperando y requiere la máxima precisión temporal posible. En este segmento el margen aceptable se acota aproximadamente al ciclo de un semáforo o una detención breve, buscando evitar tanto el falso optimismo como la pérdida del servicio por llegadas anticipadas.
  * **Tramo Medio (1 - 3 km) — Objetivo ideal: MAE < 90–120 segundos:** En este rango intermedio el usuario decide si desplazarse hacia la parada o aguardar. El modelo debe mantener el error medio por debajo de los dos minutos.
  * **Tramo Lejano (> 3 km) — Objetivo ideal: MAE < 180–240 segundos:** A mayor distancia aumenta inevitablemente la variabilidad acumulada del tránsito (múltiples intersecciones semaforizadas, cambios de flujo horario y demoras en cabeceras), por lo que el error absoluto crece de forma natural. El criterio de éxito aquí es acotar el desvío promedio a un rango de 3 a 4 minutos.

### 2.4. Límites del Alcance (Out of Scope)
* **Exclusiones explícitas del MVP:**
  * Predicción de ETAs en escenarios de desvíos imprevistos o cortes de ruta activos (excluidos deliberadamente del dominio de entrenamiento), asi como la predicción fuera de la ruta establecida (No se cuentan consuficientes datos).



## 🏗️ 3. Arquitectura del Proyecto y Estructura del Repositorio

El proyecto está distribuido de la siguiente forma:

```text
├── data/                   # Datasets crudos y procesados (Excluido en .gitignore)
|   └── data-harvester-bot/   # Bot recolector de datos telemétricos, tráfico y clima (Esto es un SUBMODULO del repositorio)
├── images/                 # Recursos gráficos y capturas del análisis exploratorio
├── models/                 # Artefactos de modelos entrenados serializados
├── notebooks/              # Cuadernos Jupyter de exploración (EDA), prototipado y pipelines
├── src/                    # Código fuente modularizado
│   ├── back/               # Lógica de procesamiento, modelo e inferencia / API
│   └── front/              # Interfaz de usuario
├── .gitignore              # Exclusión de /data, entornos virtuales y temporales
├── requirements.txt        # Dependencias con versiones fijadas (version pinning)
└── README.md               # Documentación principal del proyecto
```

## ⚙️ 4. Pipeline de Datos e Ingeniería de Características

El flujo de transformación implementado convierte los logs crudos en un dataset supervisado listo para entrenamiento:

1. **Segmentación de Viajes (`trip_id`):** Ordenamiento por unidad y sentido, generando cortes de viaje ante pausas mayores a 15 minutos o retrocesos en la traza mayores a 1 km.
2. **Ingeniería Temporal Cíclica:** Conversión a UTC y transformación de la hora del día mediante funciones trigonométricas (`hora_sin`, `hora_cos`) para conservar la continuidad entre las 23:59 y las 00:00, junto con `dia_semana` y `es_fin_de_semana`.
3. **Cruce Espacial y Construcción del Target (`eta_segundos`):** Cruce por `shape_id` con el catálogo de paradas para calcular `distancia_restante_km`. El tiempo real de llegada (`tiempo_llegada`) se infiere a partir del primer reporte posterior a la desaparición de cada parada en el feed activo del viaje.
5. **Codificación de Variables Categóricas:** Mapeo binario de `current_status` (`STOPPED_AT: 0`, `IN_TRANSIT_TO: 1`) y ordinal de `occupancy_status` (`1` a `3`).

Estre proceso llevo el dataset incial de ~11500 filas a un total de ~106.831 filas

Para más detalles consultar el archivo "notebooks/02_eda_pipeline_M1"

### Cambios en la versión 2
- Features nuevas: `paradas_restantes`, `dist_proxima_parada_km`, `t_hist_entre_paradas` (calculada solo con datos de entrenamiento), `gap_adelante_km` y `adelante_detenido`.
- `dia_semana` se reemplazó por `es_fin_de_semana`.
- Con los datos ampliados, el pipeline pasó de 52.869 registros crudos a 468.635 filas.


## 💻 5. Entorno de Desarrollo y Reproducibilidad

### 5.1. Requisitos Previos

* Python `>= 3.12`
* Gestor de entornos virtuales `venv`

### 5.2. Instalación y Configuración

1. **Clonar el repositorio:**
```bash
git clone --recurse-submodules https://github.com/antobadami-ia/bus-eta-predictor.git
cd bus-eta-predictor

```

2. **Crear y activar el entorno virtual (aislamiento obligatorio):**
```bash
python -m venv venv

source venv/bin/activate

```

3. **Instalar dependencias para implementar /notebooks:**
```bash
pip install -r requirements.txt
```
En `samples/dataset_muestra.csv` hay una muestra de un día de datos crudos.

## 🚀 6. Ejecución y Uso del Sistema (MVP)

1. **Ejecutar el backend**
con el entorno virtual creado previamente y activado:
```bash
 cd src/back
 pip install -r requirements.txt
 uvicorn app.main:app
```

*(Requiere ubicar `paradas_distancia_traza.csv` (descargable desde https://drive.google.com/file/d/1nDVbtWAsbKG7WLKYq4cX7wwbgH5L9mqE/view?usp=drive_link) dentro de la carpeta `/data`, asi como el archivo GTFS.zip descargado desde https://www.mbta.com/developers/gtfs).*

Es necesario crear un archivo .env (basarse en .example.env) dentro del back donde se colocaran las API key de Tomtom y MBTA.
Dichas keys se pueden gestionar en https://my.tomtom.com/ y https://api-v3.mbta.com/portal respectivamente

2. **Ejecutar frontend:**
```bash
    cd src/front # pararse en el directorio del frontend
    npm install     # Instalación de dependencias
    npm run dev     # Iniciar app web
```

Los modelos entrenados y la tabla histórica ya están incluidos en models/


## 📊 7. Resultados de la versión 1

La evaluación del modelo atravesó tres etapas iterativas para garantizar que las métricas obtenidas reflejen la capacidad real de generalización en un entorno productivo de transporte urbano y no artefactos estadísticos derivados del muestreo.

### 7.1. Primera Iteración: Particionado con Fuga de Datos (*Data Leakage*)

En una primera aproximación exploratoria, la división entre entrenamiento, validación y prueba (70% / 10% / 20%) se realizó mediante cortes por índice o sin agrupar por marca temporal exacta (*timestamp*), permitiendo que registros correspondientes a un mismo instante o a un mismo viaje en curso quedaran repartidos simultáneamente en entrenamiento y prueba. Bajo ese esquema inicial se obtuvieron las siguientes métricas:

| Iteración Inicial (Con *Data Leakage*) | MAE (segundos) | RMSE (segundos) | $R^2$ |
| :--- |  :---: | :---: | :---: |
| **LightGBM Regressor (Split por índice)** | **153.11 s (2.55 min)** | **224.97 s (3.75 min)** | **0.9045** |

* **Diagnóstico del problema:** En el dataset, una misma captura temporal (`date_time`) contiene decenas de filas simultáneas (distintos colectivos circulando al mismo tiempo y múltiples paradas futuras para cada viaje). Al cortar por número de fila en lugar de hacerlo por marca temporal estricta, **registros del mismo minuto —e incluso del mismo recorrido— quedaban partidos entre entrenamiento y prueba**. En consecuencia, el modelo no necesitaba predecir el futuro: simplemente reconocía el estado exacto del tránsito de ese instante ya visto en entrenamiento (apoyándose además en valores únicos de `temperature_2m` y `relative_humidity_2m` que funcionaban como una "huella digital" de cada hora), inflando artificialmente el desempeño en prueba (MAE de 153.11 s y $R^2$ de 0.9045).

---

### 7.2. Corrección Metodológica: Split Temporal Estricto y Eliminación de features climáticas

Para eliminar por completo la fuga de información, se reestructuró la validación ordenando estrictamente por `date_time` y fijando umbrales temporales mediante cuantiles exactos (`t_train = quantile(0.70)` y `t_val = quantile(0.80)`), asegurando que **ningún timestamp quede partido** y que el conjunto de prueba represente exclusivamente el futuro cronológico continuo respecto al entrenamiento.

Al reevaluar bajo este esquema estricto, se comparó el impacto de conservar o excluir las variables meteorológicas:

| Modelo / Enfoque (Split Temporal Estricto) | MAE (segundos) | RMSE (segundos) | MAPE (%) | $R^2$ |
| :--- | :---: | :---: | :---: | :---: |
| **LightGBM (Con variables climáticas)** | **158.70 s (2.64 min)** | **230.86 s (3.85 min)** | **23.45%** | **0.8956** |
| **LightGBM Final (Sin variables climáticas)** | **159.11 s (2.65 min)** | **230.78 s (3.85 min)** | **23.33%** | **0.8957** |

* **Impacto de la validación estricta:** Al eliminar el *data leakage*, el error global se estabilizó en torno a **~159 segundos** (subiendo apenas ~6 segundos respecto a la medición optimista inicial) y el $R^2$ pasó de 0.9045 a **0.8957**. Esta mínima diferencia confirma que el modelo mantiene una capacidad predictiva robusta sobre datos futuros nunca vistos.
* **Por qué se excluyeron las variables climáticas:** El conjunto de datos abarca una ventana temporal acotada de aproximadamente **53 horas continuas (4 al 6 de noviembre de 2026)**. En un horizonte de apenas dos días y medio, la temperatura y la humedad no representan diversidad climática estacional, sino que funcionan como **proxies temporales** (es decir, el árbol de decisión utiliza valores específicos de temperatura para memorizar la franja horaria o el día exacto de recolección). Al retirar dichas variables, las métricas en prueba se mantuvieron prácticamente idénticas (mejorando incluso levemente el RMSE a **230.78 s**, el MAPE a **23.33%** y el $R^2$ a **0.8957**), logrando un modelo más interpretable y libre de sobreajuste temporal.
* **Cómo resolverlo en futuras iteraciones:** Para incorporar el clima como una señal predictiva genuina (por ejemplo, el impacto de lluvias intensas sobre la congestión vial) sin inducir sobreajuste, es necesario ampliar la recolección histórica a múltiples semanas o meses que incluyan diversas condiciones meteorológicas en las mismas franjas horarias.


### 7.3. Importancia de Variables (*Feature Importance*)

Para auditar qué señales impulsan las predicciones del modelo definitivo, se evaluó la importancia de las características mediante dos criterios complementarios de LightGBM: **frecuencia de cortes (*split*)**, que mide cuántas veces se utiliza una variable para dividir nodos en los árboles, y **ganancia (*gain*)**, que cuantifica la reducción real del error (función de pérdida) aportada por cada variable.

| Ranking | Por Ganancia Real (*Gain*) | Ganancia Total | Por Frecuencia de Cortes (*Split*) | Cantidad de Cortes |
| :---: | :--- | :---: | :--- | :---: |
| **1** | **`distancia_restante_km`** | 1.247.441 | **`hora_sin`** | 1.095 |
| **2** | **`eta_teorico_actual`** | 278.666 | **`distancia_en_traza`** | 999 |
| **3** | **`hora_sin`** | 202.457 | **`hora_cos`** | 878 |
| **4** | **`distancia_en_traza`** | 157.901 | **`distancia_restante_km`** | 736 |
| **5** | **`hora_cos`** | 114.140 | **`current_travel_time`** | 338 |
| **6** | **`eta_teorico_freeflow`** | 66.937 | **`direction_id`** | 327 |
| **7** | **`direction_id`** | 53.546 | **`ratio_velocidad`** | 258 |
| **8** | **`progreso_recorrido`** | 44.878 | **`progreso_recorrido`** | 242 |
| **9** | **`current_travel_time`** | 32.579 | **`current_speed`** | 235 |
| **10** | **`free_flow_speed`** | 31.800 | **`free_flow_speed`** | 232 |

* **Jerarquía Física y Espacial (*Gain*):** El análisis por ganancia confirma que **`distancia_restante_km`** es por amplio margen el predictor más determinante del modelo (concentrando más del 53% de la ganancia total acumulada), seguido por **`eta_teorico_actual`**. Esto evidencia que el modelo toma la estimación cinemática base y la distancia pendiente como ancla, y luego aplica correcciones no lineales sobre ellas.
* **Ajuste Dinámico por Contexto Horario y Geográfico (*Split*):** Mientras que la distancia determina la magnitud base del tiempo de viaje, las componentes cíclicas horarias (**`hora_sin`**, **`hora_cos`**) y la ubicación exacta en el corredor (**`distancia_en_traza`**, **`direction_id`**) encabezan la cantidad de divisiones en los árboles. El modelo utiliza estas variables para refinar continuamente la estimación según los patrones de congestión por franja horaria, el sentido de circulación y las demoras locales características de cada tramo del recorrido.
* **Variables de Baja Contribución (`current_status_encoded`):** Se observa que `current_status_encoded` registra una ganancia nula (`0.0`), indicando que su información resulta redundante frente a las métricas cinemáticas continuas (`current_speed`, `ratio_velocidad`) y puede ser descartada en futuras simplificaciones del *pipeline* sin pérdida de precisión.
---
### 7.4. Evaluación por Tramo de Distancia y Contraste con los Objetivos

Para evaluar la utilidad operativa del modelo en distintos horizontes de decisión del pasajero, se desagregó el rendimiento del conjunto de prueba (*test set*) según la distancia restante hasta la parada:

| Tramo de Distancia | Registros ($n$) | MAE Obtenido (s) | Objetivo Ideal (MAE) | MAPE Obtenido (%) | Estado frente al Objetivo |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **`< 1 km` (Cerca)** | 5.422 | **86.59 s** (~1.44 min) | **< 45–60 s** | 32.07% | Por encima del ideal (+26.6 s) |
| **`1 - 3 km` (Medio)** | 8.253 | **150.65 s** (~2.51 min) | **< 90–120 s** | 22.64% | Por encima del ideal (+30.7 s) |
| **`> 3 km` (Lejos)** | 7.694 | **219.30 s** (~3.66 min) | **< 180–240 s** | 17.90% | **Cumplido (dentro del rango)** |

* **Tramo Lejano (`> 3 km`) — Objetivo cumplido (`219.30 s` vs. meta `< 180–240 s`):** En trayectos largos, el modelo logra acotar el desvío medio a **3.66 minutos** con un error relativo de apenas **17.90%**, situándose plenamente dentro del umbral de éxito planteado (3 a 4 minutos). Esto demuestra que el algoritmo captura eficazmente la velocidad comercial promedio de los corredores y el impacto acumulado de la franja horaria a lo largo de múltiples cuadras.
* **Tramo Medio (`1 - 3 km`) — Desvío moderado (`150.65 s` vs. meta `< 90–120 s`):** El error medio se ubica en **2.51 minutos**, superando en aproximadamente 30 segundos el límite superior ideal de 2 minutos. En esta escala intermedia entran en juego secuencias específicas de semáforos y detenciones por ascenso/descenso de pasajeros en paradas intermedias que presentan alta variabilidad entre servicios consecutivos.
* **Tramo Cercano (`< 1 km`) — Principal oportunidad de mejora (`86.59 s` vs. meta `< 45–60 s`):** Si bien el modelo reduce drásticamente el error absoluto respecto a los tramos largos (bajando a **1.44 minutos**), supera en aproximadamente 27 segundos el umbral ideal de 45–60 s. *(Nota: el MAPE del 32.07% en este tramo responde a una distorsión matemática propia de dividir por tiempos remanentes muy pequeños).*

### 7.5. Comparativa frente al Baseline Físico (`eta_teorico_actual`)

Para cuantificar la ganancia real aportada por el aprendizaje automático frente a un enfoque determinista tradicional, se contrastaron las predicciones del modelo **LightGBM Final** contra el *baseline* físico sobre el mismo conjunto de prueba (*test set*):

#### Comparación Global

| Métrica | Baseline Físico (`eta_teorico_actual`) | LightGBM Final | Reducción del Error (%) |
| :--- | :---: | :---: | :---: |
| **MAE (segundos)** | 503,11 s (~8,39 min) | **159,11 s** (~2,65 min) | **-68,37%** |
| **MAPE (%)** | 52,02% | **23,33%** | **-55,16%** |

#### Comparación Segmentada por Tramo de Distancia

| Tramo de Distancia | Registros ($n$) | MAE Baseline (s) | MAE LightGBM (s) | MAPE Baseline (%) | MAPE LightGBM (%) | Mejora en MAE (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`< 1 km` (Cerca)** | 5.422 | 179,85 s | **86,59 s** | 57,88% | **32,07%** | **51,85%** |
| **`1 - 3 km` (Medio)** | 8.253 | 437,96 s | **150,65 s** | 52,46% | **22,64%** | **65,60%** |
| **`> 3 km` (Lejos)** | 7.694 | 800,79 s | **219,30 s** | 47,42% | **17,90%** | **72,61%** |

* **Ganancia Global Sustancial:** El modelo reduce el error absoluto medio global en **344 segundos (~5,7 minutos)** respecto a la estimación cinemática pura, recortando el error más de dos tercios (**68,37%**).
* **Superioridad Consistente en Todos los Horizontes:** LightGBM supera ampliamente al *baseline* en los tres rangos operativos, reduciendo el error a más de la mitad incluso en distancias cortas (`< 1 km`, donde baja de ~3 minutos a **86,59 s**).
* **Mayor Impacto a Mayor Distancia:** La brecha de mejora crece proporcionalmente con la longitud del trayecto, alcanzando una reducción del **72,61% en tramos lejanos (`> 3 km`)**, donde el cálculo físico colapsa (800,79 s / ~13,3 minutos de error) al ignorar la acumulación de paradas intermedias, tiempos de ascenso/descenso de pasajeros e intersecciones semaforizadas que el modelo logra aprender a partir del dataset.

## 📈 8. Resultados de la versión 2

### Datos
Se amplió la recolección a 52.869 registros crudos (468.635 filas procesadas), de los días 4 al 6 de noviembre y 10 al 16 de diciembre de 2026.
División por días completos: entrenamiento hasta el 13/12, validación el 14/12 y test el 15 y 16/12.

### Mejoras
- Features nuevas: paradas restantes, distancia a la próxima parada, tiempo histórico entre paradas y distancia/estado del colectivo de adelante.
- `dia_semana` se reemplazó por `es_fin_de_semana`.
- Dos modelos según la distancia: uno especializado para menos de 1 km y el modelo general para el resto.

### Ablación (MAE en segundos)
| Modelo | Global | < 1 km | 1-3 km | > 3 km |
|---|---|---|---|---|
| Baseline físico | 490,8 | 178,0 | 403,4 | 781,9 |
| A: features v1 | 187,0 | 94,1 | 163,5 | 271,0 |
| B: sin dia_semana | 171,0 | 90,4 | 150,9 | 243,5 |
| C: + paradas | 169,6 | 89,1 | 149,7 | 241,8 |
| D: + histórico entre paradas | 167,7 | 88,6 | 147,6 | 239,1 |
| E: + colectivo de adelante | 165,6 | 85,9 | 145,2 | 237,8 |
| F: E + clima suave | 165,0 | 85,4 | 144,8 | 237,0 |
| G: E + clima completo | 166,1 | 84,9 | 145,5 | 239,6 |

El clima no aportó una mejora relevante, por lo que se excluyó.

### v1 original vs. v2 final (mismo test)
| Tramo | v1 | v2 | Mejora | Objetivo | ¿Cumple? |
|---|---|---|---|---|---|
| Global | 181,1 | 165,0 | 8,9 % | - | - |
| < 1 km | 94,2 | 83,3 | 11,6 % | < 45-60 | No |
| 1-3 km | 162,1 | 145,2 | 10,4 % | < 90-120 | No |
| > 3 km | 256,4 | 237,8 | 7,3 % | < 180-240 | Sí |

Frente al baseline físico, la v2 reduce el error global un 66 %.

### Limitaciones
- El test abarca solo dos días hábiles, por lo que no se evaluó el desempeño en fines de semana.
- La combinación final de modelos se eligió mirando los resultados de test, con diferencias pequeñas.
- El bot registra posiciones cada cierto intervalo (cerca de 99 s en los datos de noviembre), lo que limita la precisión en distancias cortas.
- El colectivo de adelante se calcula interpolando posiciones en el entrenamiento, pero en la API se usa la última posición reportada.

### RMSE y revisión del objetivo

| Modelo (mismo test) | MAE (s) | RMSE (s) |
|---|---|---|
| Baseline físico | 490,8 | 659,9 |
| v1 | 181,1 | 263,2 |
| v2 final | 165,0 | 245,3 |

La v2 reduce el RMSE un 63 % frente al baseline y un 7 % frente a la v1.

El objetivo global planteado inicialmente (MAE < 55 s y RMSE < 85 s) no se alcanza. Como el error crece con la distancia al destino, se reemplazó por metas de MAE según el tramo: se cumple la de más de 3 km, pero no las de menos de 1 km ni la de 1 a 3 km.

## 🎯 9. Conclusiones y Próximos Pasos

### 9.1. Logros
- La v2 reduce el error global un 66 % frente al baseline físico (de 490,8 a 165,0 s).
- Frente al modelo v1, sobre el mismo test, mejora en los tres tramos (8,9 % global).
- Se cumple el objetivo para más de 3 km; quedan pendientes los de menos de 1 km y de 1 a 3 km.

### 9.2. Aprendizajes
- Separar los datos por tiempo es necesario para evitar data leakage.
- Con pocos días, `dia_semana` perjudica la generalización.
- El clima no aportó una mejora relevante con los datos disponibles.

### 9.3. Próximos pasos
- Recolectar varias semanas, para evaluar fines de semana y condiciones de clima variadas.
- Agregar el tiempo que el colectivo lleva detenido.
- Aumentar la frecuencia de muestreo del bot para mejorar la precisión en distancias cortas.

## 🖼️ 10. Capturas de la Interfaz

### Pantalla Principal (Dashboard)
Vista general de las métricas y accesos rápidos.
![Dashboard principal](images/front.png)

