# Caso C - Fase 2 (Caracterización de variables)

## Estadística descriptiva

|                  |    mean |    std |     min |     50% |    max |   asimetria |
|:-----------------|--------:|-------:|--------:|--------:|-------:|------------:|
| voltaje_v        | 220.002 |  4.039 | 198.25  | 220     | 240.75 |      -0.002 |
| corriente_a      |  45.067 | 17.146 |   0     |  45.01  | 143.49 |       0.07  |
| factor_potencia  |   0.92  |  0.038 |   0.708 |   0.92  |   1    |      -0.132 |
| temperatura_c    |  22.001 |  6.723 |  -5.55  |  21.971 |  46.96 |       0.002 |
| humedad_pct      |  55.013 |  7.989 |  10     |  55     |  99    |       0.008 |
| velocidad_viento |  14.03  |  2.765 |   0.09  |  14.012 |  32.84 |       0.049 |
| hora_dia         |  11.503 |  6.919 |   0     |  12     |  23    |      -0.001 |
| dia_semana       |   2.995 |  2     |   0     |   3     |   6    |       0.004 |
| mes              |   6.486 |  3.453 |   1     |   6     |  12    |       0.001 |
| capacidad_mw     |  78.451 | 45.552 |  25     |  50     | 150    |       0.409 |
| antiguedad_anios |  15.694 |  8.809 |   2     |  15     |  31    |       0.069 |

## Variables más correlacionadas con el objetivo (|Spearman|)

- `corriente_a`: +0.555
- `temperatura_c`: +0.088
- `factor_potencia`: +0.076
- `humedad_pct`: -0.065
- `hora_dia`: -0.053
- `voltaje_v`: +0.029
- `capacidad_mw`: -0.013
- `dia_semana`: +0.006

## C2. Dominancia física en componentes principales

Varianza explicada: PC1 25.1%, PC2 25.0%, PC3 25.0%, PC4 24.9%

Cargas:

|                 |    PC1 |    PC2 |    PC3 |    PC4 |
|:----------------|-------:|-------:|-------:|-------:|
| voltaje_v       |  0.688 |  0.222 | -0.137 | -0.677 |
| corriente_a     | -0.161 |  0.754 | -0.603 |  0.206 |
| factor_potencia |  0.05  |  0.612 |  0.784 |  0.092 |
| temperatura_c   |  0.709 | -0.087 | -0.059 |  0.697 |

Separación nominal vs elevada (d de Cohen por componente): PC1: -0.03, PC2: +1.11, PC3: -0.63, PC4: +0.32

**Respuesta:** la componente que mejor separa carga nominal de elevada es **PC2** (d = +1.11); está dominada por `corriente_a` (+0.75), `factor_potencia` (+0.61), `voltaje_v` (+0.22).
