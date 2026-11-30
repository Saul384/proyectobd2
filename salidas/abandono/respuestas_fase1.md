# Caso B - Fase 1 (ETL)

- Registros finales: **800,000** | columnas: 19
- Distribución de `riesgo_abandono`: 0: 385,606 (48.20%), 1: 263,492 (32.94%), 2: 150,902 (18.86%)
- Tiempo de ETL: 19.3 s

## Bitácora de transformaciones

| tabla          | paso                            | detalle                          |   registros |
|:---------------|:--------------------------------|:---------------------------------|------------:|
| usuarios       | registros extraídos             |                                  |      804000 |
| sesiones_web   | registros extraídos             |                                  |     3060000 |
| ordenes_compra | registros extraídos             |                                  |     1530000 |
| usuarios       | duplicados eliminados           | user_id                          |        4000 |
| usuarios       | nulos originales                | edad                             |       47380 |
| usuarios       | centinela/fuera de rango -> NaN | edad                             |       11949 |
| usuarios       | imputación con mediana          | edad = 46                        |       59329 |
| usuarios       | texto con espacios/mayúsculas   | canal_adquisicion                |       37669 |
| usuarios       | nulos -> 'desconocido'          | canal_adquisicion                |       48120 |
| sesiones_web   | duplicados eliminados           | session_id                       |       60000 |
| sesiones_web   | nulos originales                | duracion_seg                     |      176851 |
| sesiones_web   | centinela/fuera de rango -> NaN | duracion_seg                     |       44988 |
| sesiones_web   | nulos originales                | paginas_vistas                   |      177258 |
| sesiones_web   | centinela/fuera de rango -> NaN | paginas_vistas                   |       45027 |
| sesiones_web   | texto con espacios/mayúsculas   | dispositivo_os                   |      141219 |
| sesiones_web   | nulos -> 'desconocido'          | dispositivo_os                   |      179846 |
| ordenes_compra | duplicados eliminados           | order_id                         |       30000 |
| ordenes_compra | nulos originales                | total_pagado                     |       88344 |
| ordenes_compra | centinela/fuera de rango -> NaN | total_pagado                     |       22691 |
| ordenes_compra | nulos originales                | calificacion_estrellas           |       88876 |
| ordenes_compra | centinela/fuera de rango -> NaN | calificacion_estrellas           |       22583 |
| integración    | usuarios sin sesiones           | user_id                          |       18893 |
| integración    | usuarios sin órdenes            | user_id                          |      122391 |
| integración    | imputación con mediana          | duracion_promedio_sesion = 233.5 |       24895 |
| integración    | imputación con mediana          | paginas_promedio = 6             |       24957 |
| integración    | imputación con mediana          | tasa_rebote = 0.25               |       18893 |
| integración    | imputación con mediana          | pct_movil = 0.5                  |       18893 |
| integración    | imputación con mediana          | ticket_promedio = 645.2          |      140500 |
| integración    | imputación con mediana          | dias_envio = 3                   |      122391 |
| integración    | imputación con mediana          | dias_envio_max = 4               |      122391 |
| integración    | imputación con mediana          | tasa_devoluciones = 0            |      122391 |
| integración    | imputación con mediana          | calificacion_promedio = 4        |      140784 |
| resultado      | registros finales               |                                  |      800000 |
