# Caso A - Fase 2 (Caracterización de variables)

## Estadística descriptiva

|                         |    mean |    std |     min |     50% |     max |   asimetria |
|:------------------------|--------:|-------:|--------:|--------:|--------:|------------:|
| log_monto               |   6.205 |  1.292 |   0.489 |   6.202 |  12.991 |       0.021 |
| monto_faltante          |   0.074 |  0.262 |   0     |   0     |   1     |       3.251 |
| intentos_pin            |   0.195 |  0.606 |   0     |   0     |   4     |       3.652 |
| hora                    |  11.496 |  6.923 |   0     |  11     |  23     |       0.001 |
| dia_semana              |   2.999 |  1.998 |   0     |   3     |   6     |       0.003 |
| mes                     |   6.525 |  3.448 |   1     |   7     |  12     |      -0.01  |
| edad                    |  49.535 | 18.444 |  18     |  50     |  81     |      -0.003 |
| log_ingreso             |  11.8   |  0.625 |   8.663 |  11.8   |  14.671 |      -0.007 |
| score_buro              | 659.652 | 80.935 | 300     | 660     | 850     |      -0.078 |
| antiguedad_meses        |  89.939 | 51.673 |   1     |  90     | 179     |       0.002 |
| riesgo_historico        |   0.109 |  0.079 |   0     |   0.092 |   0.665 |       1.313 |
| log_ratio_monto_ingreso |   0.101 |  0.171 |   0     |   0.043 |   4.95  |       4.749 |

## Variables más correlacionadas con el objetivo (|Spearman|)

- `intentos_pin`: +0.144
- `log_monto`: +0.095
- `log_ratio_monto_ingreso`: +0.086
- `hora`: -0.071
- `score_buro`: -0.055
- `riesgo_historico`: +0.043
- `mes`: +0.001
- `antiguedad_meses`: +0.001

## Hallazgos específicos

- Tasa de fraude en madrugada (01-05 h): 11.10% vs resto del día 4.81%
- Tasa de fraude por MCC: restaurantes: 6.19%, supermercado: 6.17%, gaming: 6.13%, viajes: 6.12%, desconocido: 6.11%, electronica: 6.07%, cripto: 6.06%
