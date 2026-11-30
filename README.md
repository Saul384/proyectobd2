# Proyecto Parcial 2 – Extracción de Conocimiento en Bases de Datos

Evaluación del segundo parcial. Se aplican las tres fases del proceso de extracción de conocimiento
(ETL → caracterización → modelado) sobre tres bases de datos SQLite y se responden las nueve
preguntas analíticas del enunciado con **Regresión Logística**, **XGBoost** y una **Red Neuronal con
backpropagation**.

| Caso | Base de datos | Problema | Variable objetivo |
|---|---|---|---|
| A | `fintech_fraud.db` | Detección de fraude con tarjeta | `is_fraud` (0 legítima, 1 fraude) |
| B | `ecommerce_churn_ltv.db` | Abandono de clientes (churn) | `riesgo_abandono` (0 bajo, 1 medio, 2 alto) |
| C | `smart_grid_energy.db` | Estabilidad de red eléctrica | `nivel_carga` (0 nominal, 1 elevada, 2 sobrecarga crítica) |

---

## 1. Estructura del repositorio

```
proyecto 2/
├── proyecto2.py          # Script único: 3 casos × 3 fases
├── Reporte_Proyecto_Parcial2.pdf   # Reporte formal entregado
├── recursos/             # Logo institucional usado en la portada
├── requirements.txt      # Dependencias
├── README.md
├── data/                 # (no se sube) aquí van los 3 archivos .db
└── salidas/
    ├── fraude/  abandono/  red/
    │   ├── figuras/                  # Gráficas numeradas: Figura <caso>.<fase>.<n>
    │   ├── tablas/                   # CSV con bitácora ETL, métricas, umbrales, etc.
    │   ├── respuestas_fase{1,2,3}.md # Resumen con los números que responden cada pregunta
    │   ├── resultados_fase{2,3}.json # Resultados en formato máquina
    │   ├── indice_figuras_fase*.csv  # Índice de figuras (número, título, archivo)
    │   └── datos_limpios.parquet     # (no se sube) salida del ETL
```

Las gráficas se numeran como **Figura A.3.2** = caso A (fraude), fase 3, figura 2.

## 2. Instalación

Requiere Python 3.11+ (probado con Python 3.14 en Windows 11).

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Las bases de datos **no están en el repositorio** (cada una pesa entre 200 y 415 MB y GitHub limita
los archivos a 100 MB). Copia `fintech_fraud.db`, `ecommerce_churn_ltv.db` y `smart_grid_energy.db`
a la carpeta `data/`, o indica su ubicación con `--datos`.

## 3. Ejecución

```powershell
# Todo (3 casos × 3 fases)
python proyecto2.py

# Un caso / una fase
python proyecto2.py --caso fraude --fase 1
python proyecto2.py --caso abandono --fase 3

# Bases en otra carpeta
python proyecto2.py --fase 1 --datos "C:\Users\<usuario>\Downloads"

# Prueba rápida con una muestra pequeña
python proyecto2.py --caso red --fase 3 --muestra 60000 --epocas-max 60
```

| Parámetro | Valor por defecto | Descripción |
|---|---|---|
| `--caso` | `todos` | `fraude`, `abandono`, `red` o `todos` |
| `--fase` | `todas` | `1`, `2`, `3` o `todas` |
| `--datos` | `data/` | Carpeta con los `.db` |
| `--muestra` | `600000` | Registros usados en la fase 3 (muestreo estratificado; `0` = todos) |
| `--epocas-max` | `150` | Techo de épocas de la red neuronal (mínimo 50) |
| `--arboles` | `1000` | Techo de árboles de XGBoost (800–1000) |
| `--iter-lr` | `300` | Iteraciones máximas de la Regresión Logística (150–300) |

**Rendimiento.** La fase 1 lee cada base una sola vez y guarda el resultado en `.parquet`; las fases
2 y 3 parten de ese archivo, por lo que no se repite el ETL. Los tipos se reducen a `float32`/`int8`
para ahorrar memoria. La fase 3 usa una muestra estratificada configurable (`--muestra`) para que
el entrenamiento sea viable en una laptop (probado en Ryzen 5 de 6 núcleos y 16 GB de RAM, sin GPU).

## 4. Fase 1 – ETL

Las tres bases contienen errores intencionales. Cada corrección queda registrada en
`salidas/<caso>/tablas/bitacora_etl.csv`.

| Problema detectado | Ejemplo | Tratamiento |
|---|---|---|
| Valores centinela | `-999`, `999999.9` | Se convierten a nulo y se imputan |
| Valores fuera de rango físico | voltaje `-50`, score de buró fuera de 300–850 | Se convierten a nulo y se imputan |
| Texto inconsistente | `'  masivo '` vs `'Masivo'` | `strip()` + minúsculas |
| Números guardados como texto | `'224.47 V'` | Se elimina la unidad y se convierte a número |
| Registros duplicados | `tx_id`, `client_id`, `user_id`, `lectura_id` repetidos | Se conserva el primero |
| Categorías nulas | `segmento`, `moneda`, `canal_adquisicion` | Categoría `desconocido` |
| Numéricos nulos | `monto`, `edad`, `temperatura_c` | Mediana (por moneda, por subestación o interpolación temporal por zona, según el caso) |

**Integración:**

- **Caso A:** `transacciones ⋈ clientes ⋈ comercios`, con variables derivadas: hora, día de la semana,
  mes, madrugada (01–05 h), log del monto y razón monto/ingreso mensual.
- **Caso B:** agregación por usuario de `sesiones_web` (tasa de rebote, duración promedio de sesión,
  páginas promedio, % móvil) y de `ordenes_compra` (número de órdenes, gasto, días de envío, tasa de
  devoluciones, calificación).
- **Caso C:** `lecturas_medidores ⋈ subestaciones ⋈ telemetria_clima` (por zona y hora). La base no
  trae etiqueta de carga, así que se construye `nivel_carga` a partir de percentiles del consumo:
  Nominal ≤ P75 < Elevada ≤ P95 < **Sobrecarga Crítica**. El consumo **no** se usa como predictor,
  para evitar fuga de información.

## 5. Fase 2 – Caracterización de variables

Para cada caso: estadística descriptiva (media, desviación, percentiles, asimetría), distribución
de la variable objetivo, histogramas por clase, matriz de correlación de Spearman y proporción de
clases por variable categórica. Además, gráficas específicas de cada caso: fraude por hora y MCC,
variables de navegación y logística por nivel de riesgo, y PCA de variables físicas de la red
(pregunta C2).

## 6. Fase 3 – Entrenamiento, épocas y resultados

División estratificada **70 % entrenamiento / 15 % validación / 15 % prueba**. Las variables
numéricas se estandarizan y las categóricas se codifican con one-hot.

| Modelo | Configuración | Criterio de convergencia |
|---|---|---|
| Regresión Logística | `lbfgs`, `max_iter = 300`, `tol = 1e-7` | Convergencia del optimizador o 300 iteraciones |
| XGBoost | `n_estimators = 1000` (techo), `learning_rate = 0.05`, `max_depth = 6`, `hist` | Parada temprana: 50 árboles sin mejorar el log-loss de validación |
| Red Neuronal | MLP 128-64-32 ReLU, Adam (lr = 0.001), batch 512, backpropagation | **Mínimo 50 épocas**; después, parada con paciencia de 15 épocas y restauración de la mejor época (mínimo `val_loss`) |

En cada época de la red se registran `train_loss` y `val_loss`
(`salidas/<caso>/tablas/historial_red_neuronal.csv`). La **época de divergencia** es la primera tras
la cual `val_loss` sube tres épocas seguidas mientras `train_loss` sigue bajando (sobreajuste).

### Preguntas analíticas y dónde se responden

| Pregunta | Método | Salida |
|---|---|---|
| A1 Umbral operativo | Barrido de umbrales 0.01–0.99: recall vs FPR (incluye 0.65 y 0.82) | `fraude/tablas/umbrales.csv`, Figura A.3.2 |
| A2 No linealidad | PR-AUC de RL vs XGBoost vs Red Neuronal; RL + interacciones (monto alto × madrugada × MCC); interacciones SHAP de XGBoost | Figuras A.3.3–A.3.4 |
| A3 Ruido de etiqueta | Curvas `train_loss` / `val_loss` por época | Figura A.3.1 |
| B1 Detección temprana | AUC univariada Riesgo Medio vs Alto y RL con las 4 variables | Figura B.3.4 |
| B2 Espacio latente | PCA: varianza de los 5 primeros componentes; Macro F1 de RL y XGBoost solo con esos 5 componentes | Figura B.3.5 |
| B3 Canal de adquisición | Tasa de falsos negativos en Riesgo Alto por canal | Figura B.3.6 |
| C1 Sobrecarga crítica | Recall y precisión de la Red Neuronal en la Clase 2 con T > 30 °C en zonas industriales | Figura C.3.4 |
| C2 Dominancia física | Cargas del PCA (voltaje, corriente, factor de potencia, temperatura) y d de Cohen nominal vs elevada | Figura C.2.5 |
| C3 Infraestructura | Error de clasificación y frecuencia de sobrecargas, subestaciones antes de 2005 vs modernas (χ²) | Figura C.3.5 |

Los números de cada respuesta se generan automáticamente en `salidas/<caso>/respuestas_fase3.md`.

## 7. Resultados

Corrida final con una muestra estratificada de 600,000 registros por caso. La fase 3 completa tardó
unos 16 minutos en una laptop con Ryzen 5 de 6 núcleos y 16 GB de RAM. El detalle completo está en
`salidas/<caso>/respuestas_fase3.md`.

### Convergencia

| Caso | RL (iteraciones) | XGBoost (mejor árbol / techo) | Red Neuronal (épocas / óptima) |
|---|---|---|---|
| A Fraude | 42 / 300 | 121 / 1000 | 50 / 5 |
| B Abandono | 39 / 300 | 750 / 1000 | 50 / 11 |
| C Red eléctrica | 32 / 300 | 490 / 1000 | 50 / 19 |

### Caso A – Detección de fraude

| Modelo | PR-AUC | ROC-AUC |
|---|---|---|
| Regresión Logística | 0.2042 | 0.7041 |
| XGBoost | **0.2200** | 0.7165 |
| Red Neuronal | 0.2086 | 0.7067 |
| RL + interacciones | 0.2215 | 0.7169 |

- **A1:** con ningún umbral se logra recall ≥ 80 % con FPR < 1.5 %. Con 0.65 y 0.82 el recall es
  menor al 2 %. Para capturar el 80 % del fraude hay que bajar el umbral a ≈ 0.03, lo que bloquea
  entre 68 % y 72 % de los clientes legítimos. Con FPR < 1.5 % (umbral ≈ 0.26) solo se captura
  ≈ 14–15 % del fraude.
- **A2:** XGBoost mejora el PR-AUC de la RL en +0.016 (+7.7 %) y la Red Neuronal en +0.004 (+2.2 %).
  La combinación monto alto + madrugada concentra 23–25 % de fraude (lift ≈ 4×). Al agregar esas
  interacciones a la RL se cierra toda la brecha con XGBoost. Las categorías MCC casi no influyen
  (todas tienen ≈ 6.1 % de fraude).
- **A3:** la `val_loss` de la red alcanza su mínimo en la **época 5**. A partir de ahí la `train_loss`
  sigue bajando y la `val_loss` sube: la red empieza a memorizar el ruido de etiqueta.

### Caso B – Abandono de clientes

| Modelo | Accuracy | Macro F1 |
|---|---|---|
| Regresión Logística | 0.8607 | 0.8519 |
| XGBoost | **0.8757** | **0.8682** |
| Red Neuronal | 0.8757 | 0.8678 |

- **B1:** para distinguir Riesgo Medio de Riesgo Alto, la variable más discriminante es
  `dias_envio` (AUC 0.726), seguida de `duracion_promedio_sesion` (AUC 0.306, relación inversa),
  `tasa_rebote` (0.656) y `tasa_devoluciones` (0.564). Las 4 variables juntas logran AUC 0.811.
- **B2:** los 5 primeros componentes principales explican el **56.4 %** de la varianza. Con solo esos
  componentes, el Macro F1 baja 0.039 (−4.5 %) en la RL y 0.039 (−4.5 %) en XGBoost.
- **B3:** la tasa de falsos negativos en Riesgo Alto es parecida en todos los canales (14–17 %).
  Social_Ads tiene la menor (≈ 12 %). La mayor está en Paid_Search (Red Neuronal, 15.4 %) y en Email
  (RL y XGBoost, 15–17 %).

### Caso C – Estabilidad de red eléctrica

| Modelo | Accuracy | Macro F1 |
|---|---|---|
| Regresión Logística | 0.8495 | 0.6787 |
| XGBoost | **0.8708** | **0.7255** |
| Red Neuronal | 0.8700 | 0.7252 |

- **C1:** con T > 30 °C en zonas industriales (4,839 lecturas de prueba, 873 sobrecargas), la Red
  Neuronal identifica la Sobrecarga Crítica con **recall 49.7 %** y **precisión 79.1 %**.
- **C2:** las 4 variables físicas casi no están correlacionadas: cada componente explica ≈ 25 % de
  la varianza. La que separa la carga nominal de la elevada es **PC2** (d de Cohen = +1.11),
  dominada por `corriente_a` (+0.75) y `factor_potencia` (+0.61), con poco peso del voltaje (+0.22)
  y nada de la temperatura. Es la combinación de la potencia activa (P = V·I·FP): a voltaje casi
  constante, la carga sube con la corriente y el factor de potencia. Ver Figura C.2.5.
- **C3:** las subestaciones anteriores a 2005 **no** tienen más errores (12.8–14.8 % frente a
  13.0–15.2 % de las modernas) y tienen ligeramente **menos** sobrecargas (4.83 % frente a 5.08 %;
  χ² = 122.9, p < 0.001). La diferencia es estadísticamente significativa por el tamaño de la
  muestra, pero pequeña en la práctica.

## 8. Autores

Proyecto Parcial 2 – Extracción de Conocimiento en Bases de Datos.
Docente: M.C.C. Emmanuel Martínez Hernández.
