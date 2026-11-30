# Caso B - Fase 2 (Caracterización de variables)

## Estadística descriptiva

|                          |     mean |      std |   min |     50% |     max |   asimetria |
|:-------------------------|---------:|---------:|------:|--------:|--------:|------------:|
| edad                     |   45.983 |   15.82  | 18    |  46     |    74   |       0.002 |
| suscripcion_prime        |    0.321 |    0.467 |  0    |   0     |     1   |       0.767 |
| n_sesiones               |    3.75  |    1.937 |  0    |   4     |    16   |       0.515 |
| duracion_promedio_sesion |  243.778 |  101.803 |  5    | 233.5   |  1501   |       0.985 |
| paginas_promedio         |    6.093 |    2.111 |  1    |   6     |    20   |       0.222 |
| tasa_rebote              |    0.292 |    0.284 |  0    |   0.25  |     1   |       0.812 |
| pct_movil                |    0.47  |    0.293 |  0    |   0.5   |     1   |       0.099 |
| sin_sesiones             |    0.024 |    0.152 |  0    |   0     |     1   |       6.274 |
| n_ordenes                |    1.875 |    1.369 |  0    |   2     |    12   |       0.727 |
| gasto_total              | 1342.68  | 1378.9   |  0    | 981.24  | 32752.5 |       1.882 |
| ticket_promedio          |  750.846 |  500.294 | 18.21 | 645.202 | 21039.5 |       3.609 |
| dias_envio               |    3.451 |    1.782 |  1    |   3     |    19   |       1.143 |
| dias_envio_max           |    4.358 |    2.226 |  1    |   4     |    20   |       0.898 |
| tasa_devoluciones        |    0.088 |    0.224 |  0    |   0     |     1   |       2.832 |
| calificacion_promedio    |    4.028 |    0.72  |  1    |   4     |     5   |      -0.635 |
| sin_ordenes              |    0.153 |    0.36  |  0    |   0     |     1   |       1.928 |

## Variables más correlacionadas con el objetivo (|Spearman|)

- `paginas_promedio`: -0.718
- `calificacion_promedio`: -0.674
- `dias_envio`: +0.639
- `dias_envio_max`: +0.578
- `duracion_promedio_sesion`: -0.442
- `tasa_rebote`: +0.426
- `suscripcion_prime`: -0.370
- `tasa_devoluciones`: +0.277

## Medias por nivel de riesgo

|              |   tasa_rebote |   duracion_promedio_sesion |   dias_envio |   tasa_devoluciones |
|:-------------|--------------:|---------------------------:|-------------:|--------------------:|
| Riesgo Bajo  |         0.181 |                    282.67  |        2.418 |               0.034 |
| Riesgo Medio |         0.338 |                    227.576 |        3.863 |               0.11  |
| Riesgo Alto  |         0.495 |                    172.685 |        5.371 |               0.186 |
