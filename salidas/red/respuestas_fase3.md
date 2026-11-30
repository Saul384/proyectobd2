# Caso C - Fase 3 (Estabilidad de red eléctrica)

## Épocas y criterios de convergencia

- **Regresión Logística:** 32 iteraciones (máx_iter = 300; convergió).
- **XGBoost:** techo de 1000 árboles, learning_rate = 0.05; mejor número de árboles por validación = 490.
- **Red Neuronal:** 128-64-32 ReLU, Adam lr=0.001, batch 512; 50 épocas entrenadas (mínimo 50); época óptima (mínimo val_loss) = 19.

## Métricas en prueba

| modelo              |   accuracy |   f1_macro |   precision_macro |   recall_macro |   log_loss |
|:--------------------|-----------:|-----------:|------------------:|---------------:|-----------:|
| Regresión Logística |     0.8495 |     0.6787 |            0.778  |         0.6335 |     0.3851 |
| XGBoost             |     0.8708 |     0.7255 |            0.8012 |         0.682  |     0.3124 |
| Red Neuronal        |     0.87   |     0.7252 |            0.8079 |         0.6811 |     0.3156 |

## C1. Anticipación de sobrecarga crítica

| modelo              | subconjunto                |     n |   eventos_clase2 |   recall |   precision |
|:--------------------|:---------------------------|------:|-----------------:|---------:|------------:|
| Regresión Logística | T>30 °C e industrial       |  4839 |              873 |   0.4192 |      0.8243 |
| Regresión Logística | Todo el conjunto de prueba | 90000 |             4500 |   0.3596 |      0.7828 |
| XGBoost             | T>30 °C e industrial       |  4839 |              873 |   0.5143 |      0.7715 |
| XGBoost             | Todo el conjunto de prueba | 90000 |             4500 |   0.4493 |      0.7834 |
| Red Neuronal        | T>30 °C e industrial       |  4839 |              873 |   0.4971 |      0.7905 |
| Red Neuronal        | Todo el conjunto de prueba | 90000 |             4500 |   0.436  |      0.8118 |

**Respuesta:** con T > 30 °C en zonas industriales (4,839 lecturas de prueba, 873 sobrecargas), la Red Neuronal logra recall **49.71%** y precisión **79.05%** en la Clase 2.

## C3. Vulnerabilidad por infraestructura

| modelo              | grupo            |     n |   tasa_error |
|:--------------------|:-----------------|------:|-------------:|
| Regresión Logística | Antes de 2005    | 27756 |       0.1481 |
| Regresión Logística | 2005 o posterior | 62244 |       0.1515 |
| XGBoost             | Antes de 2005    | 27756 |       0.1283 |
| XGBoost             | 2005 o posterior | 62244 |       0.1297 |
| Red Neuronal        | Antes de 2005    | 27756 |       0.1298 |
| Red Neuronal        | 2005 o posterior | 62244 |       0.1301 |

- Frecuencia de Sobrecarga Crítica: antes de 2005 = **4.83%**, 2005 o posterior = **5.08%** (χ² = 122.9, p = 1.43e-28; diferencia significativa al 5 %).
