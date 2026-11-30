# Caso C - Fase 1 (ETL)

- Registros finales: **4,500,000** | columnas: 20
- Distribución de `nivel_carga`: 0: 3,375,006 (75.00%), 1: 899,996 (20.00%), 2: 224,998 (5.00%)
- Tiempo de ETL: 27.9 s

## Bitácora de transformaciones

| tabla              | paso                                                                                            | detalle                  |   registros |
|:-------------------|:------------------------------------------------------------------------------------------------|:-------------------------|------------:|
| subestaciones      | registros extraídos                                                                             |                          |         200 |
| telemetria_clima   | registros extraídos                                                                             |                          |      808000 |
| lecturas_medidores | registros extraídos                                                                             |                          |     4590000 |
| telemetria_clima   | texto con espacios/mayúsculas                                                                   | zona                     |       37817 |
| telemetria_clima   | sin zona (no se puede unir) -> eliminadas                                                       | zona                     |       48478 |
| telemetria_clima   | nulos originales                                                                                | temperatura_c            |       44997 |
| telemetria_clima   | centinela/fuera de rango -> NaN                                                                 | temperatura_c            |       11393 |
| telemetria_clima   | nulos originales                                                                                | humedad_pct              |       44966 |
| telemetria_clima   | centinela/fuera de rango -> NaN                                                                 | humedad_pct              |       11297 |
| telemetria_clima   | lecturas repetidas zona-hora promediadas                                                        | zona, hora_idx           |      628539 |
| telemetria_clima   | interpolación temporal por zona                                                                 | temperatura_c            |         239 |
| telemetria_clima   | interpolación temporal por zona                                                                 | humedad_pct              |         230 |
| lecturas_medidores | duplicados eliminados                                                                           | lectura_id               |       90000 |
| lecturas_medidores | zona tomada de subestaciones (columna original sucia)                                           | zona                     |     4500000 |
| lecturas_medidores | nulos originales                                                                                | voltaje_v                |      266207 |
| lecturas_medidores | centinela/fuera de rango -> NaN                                                                 | voltaje_v                |       67823 |
| lecturas_medidores | nulos originales                                                                                | corriente_a              |      265435 |
| lecturas_medidores | centinela/fuera de rango -> NaN                                                                 | corriente_a              |       67712 |
| lecturas_medidores | nulos originales                                                                                | factor_potencia          |      265321 |
| lecturas_medidores | centinela/fuera de rango -> NaN                                                                 | factor_potencia          |       67591 |
| lecturas_medidores | imputación con mediana por subestación                                                          | voltaje_v                |      334030 |
| lecturas_medidores | imputación con mediana por subestación                                                          | corriente_a              |      333147 |
| lecturas_medidores | imputación con mediana por subestación                                                          | factor_potencia          |      332912 |
| integración        | lecturas sin clima                                                                              | zona, hora_idx           |       14442 |
| integración        | imputación con mediana                                                                          | temperatura_c = 21.97    |       14442 |
| integración        | imputación con mediana                                                                          | humedad_pct = 55         |       14442 |
| integración        | imputación con mediana                                                                          | velocidad_viento = 14.01 |       14442 |
| objetivo           | nivel_carga: 0 nominal <= P75 (153.3 kWh) < 1 elevada <= P95 (199.9 kWh) < 2 sobrecarga crítica | consumo_kwh              |     4500000 |
| resultado          | registros finales                                                                               |                          |     4500000 |
