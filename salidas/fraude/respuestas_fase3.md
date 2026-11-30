# Caso A - Fase 3 (Detección de fraude)

Muestra de modelado: 600,000 transacciones (70 % entrenamiento, 15 % validación, 15 % prueba; estratificado).

## Épocas y criterios de convergencia

- **Regresión Logística:** 42 iteraciones (máx_iter = 300; convergió).
- **XGBoost:** techo de 1000 árboles, learning_rate = 0.05; mejor número de árboles por validación = 121.
- **Red Neuronal:** 128-64-32 ReLU, Adam lr=0.001, batch 512; 50 épocas entrenadas (mínimo 50); época óptima (mínimo val_loss) = 5.

## A1. Optimización de umbral operativo

| modelo              |   umbral |   recall |    fpr |   precision |
|:--------------------|---------:|---------:|-------:|------------:|
| Regresión Logística |     0.5  |   0.0303 | 0.0013 |      0.6073 |
| Regresión Logística |     0.65 |   0.0078 | 0.0001 |      0.7963 |
| Regresión Logística |     0.82 |   0.0005 | 0      |      1      |
| XGBoost             |     0.5  |   0.0445 | 0.0017 |      0.6266 |
| XGBoost             |     0.65 |   0.0158 | 0.0003 |      0.7632 |
| XGBoost             |     0.82 |   0.0011 | 0      |      0.8571 |
| Red Neuronal        |     0.5  |   0.0428 | 0.0019 |      0.596  |
| Red Neuronal        |     0.65 |   0.0129 | 0.0003 |      0.7474 |
| Red Neuronal        |     0.82 |   0.0011 | 0      |      0.75   |
- **Regresión Logística:** ningún umbral cumple ambas metas. Con recall ≥ 80 % (umbral 0.03) el FPR es 72.48%. Con FPR < 1.5 % (umbral 0.25) el recall máximo es 13.87%.
- **XGBoost:** ningún umbral cumple ambas metas. Con recall ≥ 80 % (umbral 0.03) el FPR es 68.52%. Con FPR < 1.5 % (umbral 0.27) el recall máximo es 14.72%.
- **Red Neuronal:** ningún umbral cumple ambas metas. Con recall ≥ 80 % (umbral 0.03) el FPR es 70.19%. Con FPR < 1.5 % (umbral 0.26) el recall máximo es 14.54%.

## A2. No linealidad del riesgo

| modelo              |   pr_auc |   roc_auc |
|:--------------------|---------:|----------:|
| Regresión Logística |   0.2042 |    0.7041 |
| XGBoost             |   0.22   |    0.7165 |
| Red Neuronal        |   0.2086 |    0.7067 |
| RL + interacciones  |   0.2215 |    0.7169 |

- PR-AUC: RL 0.2042 → XGBoost 0.2200 (+0.0158, +7.7%) y Red Neuronal 0.2086 (+0.0044, +2.2%).
- Monto alto = percentil 90 del entrenamiento (≥ 2,605.09); MCC de alto riesgo = gaming, restaurantes; madrugada = 01-05 h.
- Agregar las interacciones monto alto × madrugada × MCC a la RL cierra 109.5% de la brecha con XGBoost.

Tasa de fraude por combinación:

|   monto_alto |   es_madrugada |   mcc_alto_riesgo |   tasa_fraude |      n |   lift |
|-------------:|---------------:|------------------:|--------------:|-------:|-------:|
|            0 |              0 |                 0 |        0.042  | 206154 | 0.6857 |
|            0 |              0 |                 1 |        0.0425 |  92963 | 0.6936 |
|            0 |              1 |                 0 |        0.0951 |  54265 | 1.5527 |
|            0 |              1 |                 1 |        0.0996 |  24618 | 1.6277 |
|            1 |              0 |                 0 |        0.1022 |  22994 | 1.6688 |
|            1 |              0 |                 1 |        0.103  |  10320 | 1.6826 |
|            1 |              1 |                 0 |        0.2351 |   5942 | 3.8406 |
|            1 |              1 |                 1 |        0.2518 |   2744 | 4.1136 |

Top interacciones SHAP de XGBoost:

| interaccion                           |   shap_medio_abs |
|:--------------------------------------|-----------------:|
| hora × score_buro                     |          0.03013 |
| log_monto × hora                      |          0.0271  |
| log_monto × log_ratio_monto_ingreso   |          0.0217  |
| log_monto × score_buro                |          0.01891 |
| hora × riesgo_historico               |          0.01761 |
| log_monto × intentos_pin              |          0.01686 |
| log_ingreso × log_ratio_monto_ingreso |          0.01676 |
| score_buro × log_ratio_monto_ingreso  |          0.01608 |
| intentos_pin × score_buro             |          0.01587 |
| score_buro × riesgo_historico         |          0.01547 |

## A3. Resistencia al ruido de etiqueta

- La divergencia entre train_loss y val_loss comienza en la **época 5** (val_loss mínima en la época 5); a partir de ahí train_loss sigue bajando y val_loss sube, señal de que la red empieza a memorizar el ~1.5 % de etiquetas invertidas.
