# Caso A - Fase 1 (ETL)

- Registros finales: **4,200,000** | columnas: 25
- Distribución de `is_fraud`: 0: 3,942,890 (93.88%), 1: 257,110 (6.12%)
- Tiempo de ETL: 34.2 s

## Bitácora de transformaciones

| tabla         | paso                              | detalle                   |   registros |
|:--------------|:----------------------------------|:--------------------------|------------:|
| transacciones | registros extraídos               |                           |     4284000 |
| clientes      | registros extraídos               |                           |      502500 |
| comercios     | registros extraídos               |                           |       50250 |
| clientes      | duplicados eliminados             | client_id                 |        2500 |
| clientes      | nulos originales                  | ingreso_anual             |       29455 |
| clientes      | centinela/fuera de rango -> NaN   | ingreso_anual             |        7622 |
| clientes      | nulos originales                  | score_buro                |       29789 |
| clientes      | centinela/fuera de rango -> NaN   | score_buro                |        7475 |
| clientes      | imputación con mediana            | ingreso_anual = 1.332e+05 |       37077 |
| clientes      | imputación con mediana            | score_buro = 660          |       37264 |
| clientes      | texto con espacios/mayúsculas     | segmento                  |       23447 |
| clientes      | nulos -> 'desconocido'            | segmento                  |       29966 |
| comercios     | duplicados eliminados             | merchant_id               |         250 |
| comercios     | nulos originales                  | riesgo_historico          |        2904 |
| comercios     | centinela/fuera de rango -> NaN   | riesgo_historico          |         766 |
| comercios     | imputación con mediana            | riesgo_historico = 0.0922 |        3670 |
| comercios     | texto con espacios/mayúsculas     | categoria_mcc             |        2422 |
| comercios     | nulos -> 'desconocido'            | categoria_mcc             |        3003 |
| comercios     | texto con espacios/mayúsculas     | pais                      |        2268 |
| comercios     | nulos -> 'desconocido'            | pais                      |        2964 |
| transacciones | duplicados eliminados             | tx_id                     |       84000 |
| transacciones | texto con espacios/mayúsculas     | moneda                    |      196901 |
| transacciones | nulos -> 'desconocido'            | moneda                    |      251702 |
| transacciones | texto con espacios/mayúsculas     | dispositivo               |      197521 |
| transacciones | nulos -> 'desconocido'            | dispositivo               |      251521 |
| transacciones | nulos originales                  | monto                     |      248859 |
| transacciones | centinela/fuera de rango -> NaN   | monto                     |       62437 |
| transacciones | imputación con mediana por moneda | monto                     |      311296 |
| resultado     | registros finales                 |                           |     4200000 |
