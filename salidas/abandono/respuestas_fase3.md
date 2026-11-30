# Caso B - Fase 3 (Abandono de clientes)

## Épocas y criterios de convergencia

- **Regresión Logística:** 39 iteraciones (máx_iter = 300; convergió).
- **XGBoost:** techo de 1000 árboles, learning_rate = 0.05; mejor número de árboles por validación = 750.
- **Red Neuronal:** 128-64-32 ReLU, Adam lr=0.001, batch 512; 50 épocas entrenadas (mínimo 50); época óptima (mínimo val_loss) = 11.

## Métricas en prueba

| modelo              |   accuracy |   f1_macro |   precision_macro |   recall_macro |   log_loss |
|:--------------------|-----------:|-----------:|------------------:|---------------:|-----------:|
| Regresión Logística |     0.8607 |     0.8519 |            0.8551 |         0.849  |     0.3488 |
| XGBoost             |     0.8757 |     0.8682 |            0.8707 |         0.8657 |     0.2959 |
| Red Neuronal        |     0.8757 |     0.8678 |            0.8715 |         0.8645 |     0.2972 |

## B1. Detección temprana de transición (Clase 1 → Clase 2)

| variable                 |   auc_medio_vs_alto |   poder_medio_vs_alto |   auc_bajo_vs_medio |   poder_bajo_vs_medio |
|:-------------------------|--------------------:|----------------------:|--------------------:|----------------------:|
| dias_envio               |              0.7258 |                0.4515 |              0.8046 |                0.6092 |
| duracion_promedio_sesion |              0.3055 |                0.389  |              0.3267 |                0.3466 |
| tasa_rebote              |              0.6562 |                0.3124 |              0.6725 |                0.3451 |
| tasa_devoluciones        |              0.564  |                0.1279 |              0.5734 |                0.1467 |

- Coeficientes estandarizados (RL sólo con las 4 variables, AUC prueba = 0.811): `dias_envio` +0.912, `duracion_promedio_sesion` -0.753, `tasa_rebote` +0.543, `tasa_devoluciones` +0.187
- Variables con mayor poder discriminante en general: `paginas_promedio`, `calificacion_promedio`, `dias_envio`, `dias_envio_max`, `duracion_promedio_sesion`

## B2. Impacto del espacio latente (PCA)

- Los primeros 5 componentes explican **56.38%** de la varianza (20.3%, 14.8%, 8.1%, 6.8%, 6.3%).

| modelo              |   f1_completo |   f1_5pcs |   degradacion |   degradacion_pct |
|:--------------------|--------------:|----------:|--------------:|------------------:|
| Regresión Logística |        0.8519 |    0.8132 |        0.0387 |            0.0455 |
| XGBoost             |        0.8682 |    0.8293 |        0.0388 |            0.0447 |

## B3. Segmentación por canal de adquisición

| canal       |   Red Neuronal |   Regresión Logística |   XGBoost |
|:------------|---------------:|----------------------:|----------:|
| desconocido |          14.77 |                 16.99 |     14.67 |
| email       |          14.05 |                 17.32 |     15.36 |
| organico    |          14.51 |                 16.47 |     14.62 |
| paid_search |          15.36 |                 16.72 |     14.96 |
| referido    |          14.05 |                 16.36 |     13.91 |
| social_ads  |          12.17 |                 13.15 |     11.72 |
- Red Neuronal: mayor tasa de FN en **paid_search** (15.36%).
- Regresión Logística: mayor tasa de FN en **email** (17.32%).
- XGBoost: mayor tasa de FN en **email** (15.36%).
