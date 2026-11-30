"""
Proyecto Parcial 2 - Extracción de Conocimiento en Bases de Datos
==================================================================

Un solo script para los tres casos y las tres fases:

    Caso A  fraude  -> fintech_fraud.db        (detección de fraude)
    Caso B  abandono -> ecommerce_churn_ltv.db (abandono de clientes)
    Caso C  red     -> smart_grid_energy.db    (estabilidad de red eléctrica)

    Fase 1  ETL: extracción, limpieza, integración y guardado en .parquet
    Fase 2  Caracterización de variables (estadística descriptiva y gráficas)
    Fase 3  Entrenamiento (Regresión Logística, XGBoost, Red Neuronal),
            épocas, métricas y respuestas a las preguntas analíticas

Ejemplos:
    python proyecto2.py --caso fraude --fase 1
    python proyecto2.py --caso abandono --fase 3
    python proyecto2.py --caso todos --fase todas
    python proyecto2.py --caso red --fase 3 --muestra 100000   # prueba rápida

Las fases 2 y 3 leen el .parquet que deja la fase 1, así que no se repite el ETL.
"""
from __future__ import annotations

import argparse
import copy
import json
import sqlite3
import time
import warnings
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

BASE = Path(__file__).resolve().parent
SEMILLA = 42
SENTINELAS = [-999.0, 999999.9]  # valores basura detectados en las tres bases
MUESTRA_GRAFICAS = 200_000

sns.set_theme(style="whitegrid", context="notebook")
plt.rcParams["figure.dpi"] = 100


# =============================================================================
# Utilidades generales
# =============================================================================
def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


@dataclass
class Config:
    datos: Path
    muestra: int
    epocas_max: int
    arboles: int
    iter_lr: int


class Bitacora:
    """Registro de cada transformación del ETL (se exporta a CSV)."""

    def __init__(self) -> None:
        self.filas: list[dict] = []

    def add(self, tabla: str, paso: str, detalle: str, n: int) -> None:
        self.filas.append(dict(tabla=tabla, paso=paso, detalle=detalle, registros=int(n)))

    def df(self) -> pd.DataFrame:
        return pd.DataFrame(self.filas)


class Salida:
    """Maneja carpetas de salida y la numeración de figuras (Figura <caso>.<fase>.<n>)."""

    def __init__(self, caso: str, letra: str) -> None:
        self.caso, self.letra = caso, letra
        self.dir = BASE / "salidas" / caso
        self.dir_fig = self.dir / "figuras"
        self.dir_tab = self.dir / "tablas"
        for d in (self.dir, self.dir_fig, self.dir_tab):
            d.mkdir(parents=True, exist_ok=True)
        self.contador: dict[int, int] = {}
        self.indice: list[dict] = []
        self.respuestas: list[str] = []

    @property
    def parquet(self) -> Path:
        return self.dir / "datos_limpios.parquet"

    def iniciar_fase(self, fase: int) -> None:
        self.contador[fase] = 0
        self.indice = []
        self.respuestas = []
        for p in self.dir_fig.glob(f"{self.letra}{fase}_*.png"):
            p.unlink()

    def figura(self, fig, fase: int, nombre: str, titulo: str) -> None:
        n = self.contador.get(fase, 0) + 1
        self.contador[fase] = n
        etiqueta = f"Figura {self.letra}.{fase}.{n}"
        fig.suptitle(f"{etiqueta}. {titulo}", fontsize=11, fontweight="bold")
        fig.tight_layout()
        archivo = f"{self.letra}{fase}_{n:02d}_{nombre}.png"
        fig.savefig(self.dir_fig / archivo, dpi=150, bbox_inches="tight")
        plt.close(fig)
        self.indice.append(dict(figura=etiqueta, titulo=titulo, archivo=archivo))
        log(f"   {etiqueta}: {titulo}")

    def tabla(self, df: pd.DataFrame, nombre: str, index: bool = False) -> None:
        df.to_csv(self.dir_tab / f"{nombre}.csv", index=index, encoding="utf-8-sig")

    def responder(self, texto: str) -> None:
        self.respuestas.append(texto)

    def cerrar_fase(self, fase: int, resultados: dict | None = None) -> None:
        if self.indice:
            pd.DataFrame(self.indice).to_csv(
                self.dir / f"indice_figuras_fase{fase}.csv", index=False, encoding="utf-8-sig"
            )
        if self.respuestas:
            (self.dir / f"respuestas_fase{fase}.md").write_text(
                "\n".join(self.respuestas) + "\n", encoding="utf-8"
            )
        if resultados is not None:
            (self.dir / f"resultados_fase{fase}.json").write_text(
                json.dumps(resultados, indent=2, ensure_ascii=False, default=float), encoding="utf-8"
            )


def conectar(ruta: Path) -> sqlite3.Connection:
    if not ruta.exists():
        raise SystemExit(
            f"No se encontró {ruta}.\nCopia los archivos .db a la carpeta data/ "
            f"o indica su ubicación con --datos <carpeta>."
        )
    return sqlite3.connect(ruta.as_uri() + "?mode=ro", uri=True)  # solo lectura


def leer(con: sqlite3.Connection, sql: str) -> pd.DataFrame:
    return pd.read_sql_query(sql, con)


def a_numero(s: pd.Series, minimo=None, maximo=None) -> pd.Series:
    """Convierte a número (quita unidades tipo ' V'), y marca centinelas/fuera de rango como NaN."""
    if not pd.api.types.is_numeric_dtype(s):
        s = s.astype("string").str.replace(r"[^0-9.\-eE]", "", regex=True)
    s = pd.to_numeric(s, errors="coerce").astype("float64")
    s = s.mask(s.isin(SENTINELAS))
    if minimo is not None:
        s = s.mask(s < minimo)
    if maximo is not None:
        s = s.mask(s > maximo)
    return s


def limpiar_num(df: pd.DataFrame, col: str, bit: Bitacora, tabla: str, minimo=None, maximo=None) -> None:
    nulos0 = int(df[col].isna().sum())
    df[col] = a_numero(df[col], minimo, maximo)
    invalidos = int(df[col].isna().sum()) - nulos0
    bit.add(tabla, "nulos originales", col, nulos0)
    bit.add(tabla, "centinela/fuera de rango -> NaN", col, invalidos)


def limpiar_cat(df: pd.DataFrame, col: str, bit: Bitacora, tabla: str, relleno: str | None = "desconocido") -> None:
    s = df[col].astype("string")
    bit.add(tabla, "texto con espacios/mayúsculas", col, int((s.notna() & (s != s.str.strip())).sum()))
    s = s.str.strip().str.lower()
    if relleno is not None:
        bit.add(tabla, f"nulos -> '{relleno}'", col, int(s.isna().sum()))
        s = s.fillna(relleno)
    df[col] = s.astype("category")


def imputar_mediana(df: pd.DataFrame, cols: list[str], bit: Bitacora, tabla: str) -> None:
    for c in cols:
        n = int(df[c].isna().sum())
        if n:
            med = float(df[c].median())
            df[c] = df[c].fillna(med)
            bit.add(tabla, "imputación con mediana", f"{c} = {med:.4g}", n)


def quitar_duplicados(df: pd.DataFrame, clave: list[str], bit: Bitacora, tabla: str) -> pd.DataFrame:
    n0 = len(df)
    df = df.drop_duplicates(subset=clave, keep="first").reset_index(drop=True)
    bit.add(tabla, "duplicados eliminados", ", ".join(clave), n0 - len(df))
    return df


def reducir_memoria(df: pd.DataFrame) -> pd.DataFrame:
    for c in df.select_dtypes("float64").columns:
        df[c] = df[c].astype("float32")
    for c in df.select_dtypes("int64").columns:
        if df[c].min() >= -128 and df[c].max() <= 127:
            df[c] = df[c].astype("int8")
    return df


def muestra(df: pd.DataFrame, n: int = MUESTRA_GRAFICAS) -> pd.DataFrame:
    return df.sample(n, random_state=SEMILLA) if len(df) > n else df


# =============================================================================
# FASE 1 - ETL
# =============================================================================
def etl_fraude(cfg: Config, bit: Bitacora) -> pd.DataFrame:
    con = conectar(cfg.datos / "fintech_fraud.db")
    log("Extrayendo tablas de fintech_fraud.db ...")
    tx = leer(con, "SELECT * FROM transacciones")
    cli = leer(con, "SELECT * FROM clientes")
    com = leer(con, "SELECT * FROM comercios")
    con.close()
    for nom, d in (("transacciones", tx), ("clientes", cli), ("comercios", com)):
        bit.add(nom, "registros extraídos", "", len(d))

    log("Transformando clientes ...")
    cli = quitar_duplicados(cli, ["client_id"], bit, "clientes")
    limpiar_num(cli, "edad", bit, "clientes", 18, 100)
    limpiar_num(cli, "ingreso_anual", bit, "clientes", 1, None)
    limpiar_num(cli, "score_buro", bit, "clientes", 300, 850)
    limpiar_num(cli, "antiguedad_meses", bit, "clientes", 0, 600)
    imputar_mediana(cli, ["edad", "ingreso_anual", "score_buro", "antiguedad_meses"], bit, "clientes")
    limpiar_cat(cli, "segmento", bit, "clientes")

    log("Transformando comercios ...")
    com = quitar_duplicados(com, ["merchant_id"], bit, "comercios")
    limpiar_num(com, "riesgo_historico", bit, "comercios", 0, 1)
    imputar_mediana(com, ["riesgo_historico"], bit, "comercios")
    limpiar_cat(com, "categoria_mcc", bit, "comercios")
    limpiar_cat(com, "pais", bit, "comercios")

    log("Transformando transacciones ...")
    tx = quitar_duplicados(tx, ["tx_id"], bit, "transacciones")
    limpiar_cat(tx, "moneda", bit, "transacciones")
    limpiar_cat(tx, "dispositivo", bit, "transacciones")
    limpiar_num(tx, "monto", bit, "transacciones", 0.01, None)
    tx["monto_faltante"] = tx["monto"].isna().astype("int8")
    med_moneda = tx.groupby("moneda", observed=True)["monto"].transform("median")
    n = int(tx["monto"].isna().sum())
    tx["monto"] = tx["monto"].fillna(med_moneda).fillna(tx["monto"].median())
    bit.add("transacciones", "imputación con mediana por moneda", "monto", n)
    limpiar_num(tx, "intentos_pin", bit, "transacciones", 0, 10)
    imputar_mediana(tx, ["intentos_pin"], bit, "transacciones")

    ts = pd.to_datetime(tx["timestamp"], format="%Y-%m-%dT%H:%M:%S", errors="coerce")
    bit.add("transacciones", "timestamp inválido", "timestamp", int(ts.isna().sum()))
    tx["timestamp"] = ts
    tx = tx.dropna(subset=["timestamp"])
    tx["hora"] = tx["timestamp"].dt.hour.astype("int8")
    tx["dia_semana"] = tx["timestamp"].dt.dayofweek.astype("int8")
    tx["mes"] = tx["timestamp"].dt.month.astype("int8")
    tx["es_madrugada"] = tx["hora"].between(1, 5).astype("int8")

    log("Integrando (JOIN transacciones-clientes-comercios) ...")
    df = tx.merge(cli, on="client_id", how="left", validate="many_to_one")
    df = df.merge(com, on="merchant_id", how="left", validate="many_to_one")
    sin_cliente = int(df["edad"].isna().sum())
    sin_comercio = int(df["riesgo_historico"].isna().sum())
    bit.add("integración", "transacciones sin cliente", "client_id", sin_cliente)
    bit.add("integración", "transacciones sin comercio", "merchant_id", sin_comercio)
    imputar_mediana(df, ["edad", "ingreso_anual", "score_buro", "antiguedad_meses", "riesgo_historico"], bit, "integración")
    for c in ("segmento", "categoria_mcc", "pais"):
        if df[c].isna().any():
            df[c] = df[c].cat.add_categories(["desconocido"]).fillna("desconocido")

    df["log_monto"] = np.log1p(df["monto"])
    df["log_ingreso"] = np.log1p(df["ingreso_anual"])
    df["log_ratio_monto_ingreso"] = np.log1p(df["monto"] / (df["ingreso_anual"] / 12.0))
    df["is_fraud"] = df["is_fraud"].astype("int8")
    return reducir_memoria(df)


def etl_abandono(cfg: Config, bit: Bitacora) -> pd.DataFrame:
    con = conectar(cfg.datos / "ecommerce_churn_ltv.db")
    log("Extrayendo tablas de ecommerce_churn_ltv.db ...")
    usu = leer(con, "SELECT * FROM usuarios")
    ses = leer(con, "SELECT * FROM sesiones_web")
    ordn = leer(con, "SELECT * FROM ordenes_compra")
    con.close()
    for nom, d in (("usuarios", usu), ("sesiones_web", ses), ("ordenes_compra", ordn)):
        bit.add(nom, "registros extraídos", "", len(d))

    log("Transformando usuarios ...")
    usu = quitar_duplicados(usu, ["user_id"], bit, "usuarios")
    limpiar_num(usu, "edad", bit, "usuarios", 18, 100)
    imputar_mediana(usu, ["edad"], bit, "usuarios")
    limpiar_cat(usu, "canal_adquisicion", bit, "usuarios")
    usu["suscripcion_prime"] = usu["suscripcion_prime"].astype("int8")
    usu["riesgo_abandono"] = usu["riesgo_abandono"].astype("int8")

    log("Transformando y agregando sesiones_web ...")
    ses = quitar_duplicados(ses, ["session_id"], bit, "sesiones_web")
    limpiar_num(ses, "duracion_seg", bit, "sesiones_web", 0, 6 * 3600)
    limpiar_num(ses, "paginas_vistas", bit, "sesiones_web", 0, 500)
    limpiar_cat(ses, "dispositivo_os", bit, "sesiones_web")
    ses["es_movil"] = ses["dispositivo_os"].isin(["ios", "android"]).astype("int8")
    agg_ses = ses.groupby("user_id").agg(
        n_sesiones=("session_id", "size"),
        duracion_promedio_sesion=("duracion_seg", "mean"),
        paginas_promedio=("paginas_vistas", "mean"),
        tasa_rebote=("rebote", "mean"),
        pct_movil=("es_movil", "mean"),
    )

    log("Transformando y agregando ordenes_compra ...")
    ordn = quitar_duplicados(ordn, ["order_id"], bit, "ordenes_compra")
    limpiar_num(ordn, "total_pagado", bit, "ordenes_compra", 0.01, None)
    limpiar_num(ordn, "dias_envio", bit, "ordenes_compra", 0, 60)
    limpiar_num(ordn, "calificacion_estrellas", bit, "ordenes_compra", 1, 5)
    agg_ord = ordn.groupby("user_id").agg(
        n_ordenes=("order_id", "size"),
        gasto_total=("total_pagado", "sum"),
        ticket_promedio=("total_pagado", "mean"),
        dias_envio=("dias_envio", "mean"),
        dias_envio_max=("dias_envio", "max"),
        tasa_devoluciones=("devuelto", "mean"),
        calificacion_promedio=("calificacion_estrellas", "mean"),
    )

    log("Integrando a nivel usuario ...")
    df = usu.merge(agg_ses, left_on="user_id", right_index=True, how="left")
    df = df.merge(agg_ord, left_on="user_id", right_index=True, how="left")
    df["sin_sesiones"] = df["n_sesiones"].isna().astype("int8")
    df["sin_ordenes"] = df["n_ordenes"].isna().astype("int8")
    bit.add("integración", "usuarios sin sesiones", "user_id", int(df["sin_sesiones"].sum()))
    bit.add("integración", "usuarios sin órdenes", "user_id", int(df["sin_ordenes"].sum()))
    for c in ("n_sesiones", "n_ordenes", "gasto_total"):
        df[c] = df[c].fillna(0)
    imputar_mediana(
        df,
        ["duracion_promedio_sesion", "paginas_promedio", "tasa_rebote", "pct_movil", "ticket_promedio",
         "dias_envio", "dias_envio_max", "tasa_devoluciones", "calificacion_promedio"],
        bit, "integración",
    )
    return reducir_memoria(df)


def etl_red(cfg: Config, bit: Bitacora) -> pd.DataFrame:
    con = conectar(cfg.datos / "smart_grid_energy.db")
    log("Extrayendo tablas de smart_grid_energy.db ...")
    sub = leer(con, "SELECT * FROM subestaciones")
    cli = leer(con, "SELECT * FROM telemetria_clima")
    lec = leer(con, "SELECT * FROM lecturas_medidores")
    con.close()
    for nom, d in (("subestaciones", sub), ("telemetria_clima", cli), ("lecturas_medidores", lec)):
        bit.add(nom, "registros extraídos", "", len(d))

    log("Transformando subestaciones ...")
    sub = quitar_duplicados(sub, ["substation_id"], bit, "subestaciones")
    limpiar_cat(sub, "zona", bit, "subestaciones")
    limpiar_num(sub, "capacidad_mw", bit, "subestaciones", 1, 1000)
    limpiar_num(sub, "anio_instalacion", bit, "subestaciones", 1950, 2026)
    imputar_mediana(sub, ["capacidad_mw", "anio_instalacion"], bit, "subestaciones")

    log("Transformando telemetria_clima ...")
    limpiar_cat(cli, "zona", bit, "telemetria_clima", relleno=None)
    n = int(cli["zona"].isna().sum())
    cli = cli.dropna(subset=["zona"])
    bit.add("telemetria_clima", "sin zona (no se puede unir) -> eliminadas", "zona", n)
    limpiar_num(cli, "temperatura_c", bit, "telemetria_clima", -30, 60)
    limpiar_num(cli, "humedad_pct", bit, "telemetria_clima", 0, 100)
    limpiar_num(cli, "velocidad_viento", bit, "telemetria_clima", 0, 200)
    n0 = len(cli)
    cli = (
        cli.groupby(["zona", "hora_idx"], observed=True)[["temperatura_c", "humedad_pct", "velocidad_viento"]]
        .mean().reset_index()
    )
    bit.add("telemetria_clima", "lecturas repetidas zona-hora promediadas", "zona, hora_idx", n0 - len(cli))
    cli = cli.sort_values(["zona", "hora_idx"])
    for c in ("temperatura_c", "humedad_pct", "velocidad_viento"):
        n = int(cli[c].isna().sum())
        cli[c] = cli.groupby("zona", observed=True)[c].transform(lambda s: s.interpolate(limit_direction="both"))
        bit.add("telemetria_clima", "interpolación temporal por zona", c, n)

    log("Transformando lecturas_medidores ...")
    lec = quitar_duplicados(lec, ["lectura_id"], bit, "lecturas_medidores")
    lec = lec.drop(columns=["zona"])  # la zona confiable viene de la tabla subestaciones
    bit.add("lecturas_medidores", "zona tomada de subestaciones (columna original sucia)", "zona", len(lec))
    limpiar_num(lec, "voltaje_v", bit, "lecturas_medidores", 100, 300)
    limpiar_num(lec, "corriente_a", bit, "lecturas_medidores", 0, 5000)
    limpiar_num(lec, "factor_potencia", bit, "lecturas_medidores", 0.01, 1)
    limpiar_num(lec, "consumo_kwh", bit, "lecturas_medidores", 0, None)
    lec = lec.dropna(subset=["consumo_kwh"])
    for c in ("voltaje_v", "corriente_a", "factor_potencia"):
        n = int(lec[c].isna().sum())
        lec[c] = lec[c].fillna(lec.groupby("substation_id")[c].transform("median"))
        bit.add("lecturas_medidores", "imputación con mediana por subestación", c, n)

    log("Integrando lecturas + subestaciones + clima ...")
    df = lec.merge(sub, on="substation_id", how="left", validate="many_to_one")
    df = df.merge(cli, on=["zona", "hora_idx"], how="left")
    bit.add("integración", "lecturas sin clima", "zona, hora_idx", int(df["temperatura_c"].isna().sum()))
    imputar_mediana(df, ["temperatura_c", "humedad_pct", "velocidad_viento"], bit, "integración")

    df["hora_dia"] = (df["hora_idx"] % 24).astype("int8")
    dia = df["hora_idx"] // 24
    df["dia_semana"] = (dia % 7).astype("int8")
    df["mes"] = ((dia % 365) // 30.42).clip(upper=11).astype("int8") + 1
    df["antiguedad_anios"] = (2026 - df["anio_instalacion"]).astype("float32")
    df["pre_2005"] = (df["anio_instalacion"] < 2005).astype("int8")
    df["es_industrial"] = df["zona"].isin(["norte_industrial", "bajio_manufactura"]).astype("int8")

    # Variable objetivo: nivel de carga a partir de percentiles del consumo
    p75, p95 = df["consumo_kwh"].quantile([0.75, 0.95])
    df["nivel_carga"] = np.select(
        [df["consumo_kwh"] <= p75, df["consumo_kwh"] <= p95], [0, 1], default=2
    ).astype("int8")
    bit.add("objetivo", f"nivel_carga: 0 nominal <= P75 ({p75:.1f} kWh) < 1 elevada <= P95 ({p95:.1f} kWh) < 2 sobrecarga crítica",
            "consumo_kwh", len(df))
    return reducir_memoria(df)


def grafica_calidad(bit_df: pd.DataFrame, sal: Salida) -> None:
    pasos = ["nulos originales", "centinela/fuera de rango -> NaN", "texto con espacios/mayúsculas"]
    d = bit_df[bit_df["paso"].isin(pasos) & (bit_df["registros"] > 0)].copy()
    if d.empty:
        return
    d["columna"] = d["tabla"] + "." + d["detalle"]
    piv = d.pivot_table(index="columna", columns="paso", values="registros", aggfunc="sum", fill_value=0)
    piv = piv.loc[piv.sum(axis=1).sort_values().index]
    fig, ax = plt.subplots(figsize=(10, max(4, 0.35 * len(piv))))
    piv.plot(kind="barh", stacked=True, ax=ax, colormap="Set2")
    ax.set_xlabel("Registros afectados")
    ax.set_ylabel("")
    ax.legend(title="Problema detectado", loc="lower right")
    sal.figura(fig, 1, "calidad_datos", "Problemas de calidad detectados por columna (antes de limpiar)")

    dup = bit_df[bit_df["paso"] == "duplicados eliminados"]
    if dup["registros"].sum() > 0:
        fig, ax = plt.subplots(figsize=(7, 3.5))
        ax.barh(dup["tabla"], dup["registros"], color="#c0504d")
        for i, v in enumerate(dup["registros"]):
            ax.text(v, i, f" {v:,}", va="center")
        ax.set_xlabel("Registros duplicados eliminados")
        sal.figura(fig, 1, "duplicados", "Registros duplicados eliminados por tabla")


def fase1(caso: str, cfg: Config) -> None:
    info = CASOS[caso]
    sal = Salida(caso, info["letra"])
    sal.iniciar_fase(1)
    bit = Bitacora()
    t0 = time.time()
    df = info["etl"](cfg, bit)
    bit.add("resultado", "registros finales", "", len(df))
    df.to_parquet(sal.parquet, index=False)
    bdf = bit.df()
    sal.tabla(bdf, "bitacora_etl")
    grafica_calidad(bdf, sal)
    obj = info["objetivo"]
    dist = df[obj].value_counts().sort_index()
    sal.responder(f"# Caso {info['letra']} - Fase 1 (ETL)\n")
    sal.responder(f"- Registros finales: **{len(df):,}** | columnas: {df.shape[1]}")
    sal.responder(f"- Distribución de `{obj}`: " + ", ".join(f"{k}: {v:,} ({v / len(df):.2%})" for k, v in dist.items()))
    sal.responder(f"- Tiempo de ETL: {time.time() - t0:.1f} s")
    sal.responder("\n## Bitácora de transformaciones\n")
    sal.responder(bdf[bdf["registros"] > 0].to_markdown(index=False))
    sal.cerrar_fase(1)
    log(f"Fase 1 {caso}: {len(df):,} filas -> {sal.parquet.relative_to(BASE)} ({time.time() - t0:.1f} s)")


# =============================================================================
# FASE 2 - Caracterización de variables
# =============================================================================
def cargar(sal: Salida) -> pd.DataFrame:
    if not sal.parquet.exists():
        raise SystemExit(f"No existe {sal.parquet}. Ejecuta primero la fase 1 de este caso.")
    return pd.read_parquet(sal.parquet)


def caracterizacion_general(df: pd.DataFrame, info: dict, sal: Salida) -> None:
    obj, num, cats, nombres = info["objetivo"], info["num"], info["cats"], info["clases"]
    desc = df[num].describe(percentiles=[0.05, 0.25, 0.5, 0.75, 0.95]).T
    desc["asimetria"] = df[num].skew()
    desc["nulos"] = df[num].isna().sum()
    sal.tabla(desc.round(4), "estadistica_descriptiva", index=True)
    sal.responder("## Estadística descriptiva\n")
    sal.responder(desc[["mean", "std", "min", "50%", "max", "asimetria"]].round(3).to_markdown())

    # Distribución del objetivo
    vc = df[obj].value_counts().sort_index()
    fig, ax = plt.subplots(figsize=(7, 4))
    etiquetas = [nombres[i] for i in vc.index]
    ax.bar(etiquetas, vc.values, color=sns.color_palette("Set2", len(vc)))
    for i, v in enumerate(vc.values):
        ax.text(i, v, f"{v:,}\n({v / vc.sum():.1%})", ha="center", va="bottom", fontsize=9)
    ax.set_ylabel("Registros")
    ax.set_ylim(0, vc.max() * 1.18)
    sal.figura(fig, 2, "distribucion_objetivo", f"Distribución de la variable objetivo ({obj})")

    # Histogramas por clase
    m = muestra(df)
    cols = [c for c in num if m[c].nunique() > 2]
    ncol = 4
    nfil = int(np.ceil(len(cols) / ncol))
    fig, axes = plt.subplots(nfil, ncol, figsize=(4 * ncol, 3 * nfil))
    axes = np.atleast_1d(axes).ravel()
    pal = dict(zip(sorted(m[obj].unique()), sns.color_palette("Set2", m[obj].nunique())))
    for ax, c in zip(axes, cols):
        lo, hi = m[c].quantile([0.005, 0.995])
        sns.histplot(data=m[m[c].between(lo, hi)], x=c, hue=obj, stat="density", common_norm=False,
                     bins=40, element="step", palette=pal, ax=ax, legend=(c == cols[0]))
        ax.set_title(c, fontsize=10)
        ax.set_xlabel("")
    for ax in axes[len(cols):]:
        ax.axis("off")
    sal.figura(fig, 2, "histogramas", "Distribución de variables numéricas por clase (densidad)")

    # Correlaciones
    corr = m[num + [obj]].corr(method="spearman")
    fig, ax = plt.subplots(figsize=(0.55 * len(corr) + 3, 0.5 * len(corr) + 2))
    sns.heatmap(corr, cmap="RdBu_r", center=0, vmin=-1, vmax=1, annot=len(corr) <= 18, fmt=".2f",
                annot_kws={"size": 7}, ax=ax, cbar_kws={"shrink": 0.7})
    sal.figura(fig, 2, "correlaciones", "Matriz de correlación de Spearman")
    sal.tabla(corr.round(4), "correlaciones_spearman", index=True)
    top = corr[obj].drop(obj).abs().sort_values(ascending=False).head(8)
    sal.responder("\n## Variables más correlacionadas con el objetivo (|Spearman|)\n")
    sal.responder("\n".join(f"- `{k}`: {corr.loc[k, obj]:+.3f}" for k in top.index))

    # Categóricas vs objetivo
    if cats:
        fig, axes = plt.subplots(1, len(cats), figsize=(5 * len(cats), 4), squeeze=False)
        for ax, c in zip(axes[0], cats):
            tab = pd.crosstab(df[c], df[obj], normalize="index")
            tab.columns = [nombres[i] for i in tab.columns]
            tab.plot(kind="bar", stacked=True, ax=ax, color=sns.color_palette("Set2", tab.shape[1]), legend=False)
            ax.set_title(c)
            ax.set_xlabel("")
            ax.set_ylabel("Proporción")
            ax.tick_params(axis="x", rotation=45)
        axes[0][0].legend(loc="lower left", fontsize=8)
        sal.figura(fig, 2, "categoricas", "Proporción de clases por variable categórica")


def fase2_fraude(df: pd.DataFrame, info: dict, sal: Salida) -> dict:
    res = {}
    tasa_h = df.groupby("hora")["is_fraud"].mean()
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.plot(tasa_h.index, tasa_h.values * 100, marker="o")
    ax.axhline(df["is_fraud"].mean() * 100, ls="--", color="gray", label="tasa global")
    ax.axvspan(0.5, 5.5, color="orange", alpha=0.15, label="madrugada (01-05 h)")
    ax.set_xlabel("Hora del día")
    ax.set_ylabel("% fraude")
    ax.set_xticks(range(24))
    ax.legend()
    sal.figura(fig, 2, "fraude_por_hora", "Tasa de fraude por hora del día")

    piv = df.pivot_table(index="categoria_mcc", columns="hora", values="is_fraud", aggfunc="mean", observed=True) * 100
    fig, ax = plt.subplots(figsize=(12, 4))
    sns.heatmap(piv, cmap="Reds", ax=ax, cbar_kws={"label": "% fraude"})
    sal.figura(fig, 2, "fraude_mcc_hora", "Tasa de fraude (%) por categoría MCC y hora")

    df = df.assign(decil_monto=pd.qcut(df["monto"], 10, labels=False, duplicates="drop") + 1)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    df.groupby("decil_monto")["is_fraud"].mean().mul(100).plot(kind="bar", ax=axes[0], color="#4f81bd")
    axes[0].set_xlabel("Decil de monto (1 = más bajo)")
    axes[0].set_ylabel("% fraude")
    df.groupby("intentos_pin")["is_fraud"].mean().mul(100).plot(kind="bar", ax=axes[1], color="#c0504d")
    axes[1].set_xlabel("Intentos de PIN")
    axes[1].set_ylabel("% fraude")
    sal.figura(fig, 2, "fraude_monto_pin", "Tasa de fraude por decil de monto y por intentos de PIN")

    mcc = df.groupby("categoria_mcc", observed=True)["is_fraud"].mean().sort_values(ascending=False)
    res["tasa_fraude_mcc"] = mcc.round(4).to_dict()
    res["tasa_fraude_madrugada"] = float(df.loc[df["es_madrugada"] == 1, "is_fraud"].mean())
    res["tasa_fraude_resto"] = float(df.loc[df["es_madrugada"] == 0, "is_fraud"].mean())
    sal.responder("\n## Hallazgos específicos\n")
    sal.responder(f"- Tasa de fraude en madrugada (01-05 h): {res['tasa_fraude_madrugada']:.2%} vs resto del día {res['tasa_fraude_resto']:.2%}")
    sal.responder("- Tasa de fraude por MCC: " + ", ".join(f"{k}: {v:.2%}" for k, v in mcc.items()))
    return res


def fase2_abandono(df: pd.DataFrame, info: dict, sal: Salida) -> dict:
    vars4 = ["tasa_rebote", "duracion_promedio_sesion", "dias_envio", "tasa_devoluciones"]
    m = muestra(df)
    fig, axes = plt.subplots(1, 4, figsize=(16, 4))
    for ax, c in zip(axes, vars4):
        sns.boxplot(data=m, x="riesgo_abandono", y=c, ax=ax, showfliers=False, palette="Set2", hue="riesgo_abandono", legend=False)
        ax.set_xticks([0, 1, 2], [info["clases"][i] for i in range(3)], rotation=15)
        ax.set_xlabel("")
        ax.set_title(c)
    sal.figura(fig, 2, "variables_navegacion_logistica", "Variables de navegación y logística por nivel de riesgo")
    medias = df.groupby("riesgo_abandono")[vars4].mean()
    medias.index = [info["clases"][i] for i in medias.index]
    sal.tabla(medias.round(4), "medias_por_clase", index=True)
    sal.responder("\n## Medias por nivel de riesgo\n")
    sal.responder(medias.round(3).to_markdown())
    return {"medias_por_clase": medias.round(4).to_dict()}


def pca_red(df: pd.DataFrame, info: dict, sal: Salida) -> dict:
    """Pregunta C2: loadings del PCA sobre voltaje, corriente, factor de potencia y temperatura."""
    from sklearn.decomposition import PCA
    from sklearn.preprocessing import StandardScaler

    vars4 = ["voltaje_v", "corriente_a", "factor_potencia", "temperatura_c"]
    m = muestra(df, 300_000)
    Z = StandardScaler().fit_transform(m[vars4])
    pca = PCA(n_components=4, random_state=SEMILLA).fit(Z)
    comp = pca.transform(Z)
    cargas = pd.DataFrame(pca.components_.T * np.sqrt(pca.explained_variance_), index=vars4,
                          columns=[f"PC{i + 1}" for i in range(4)])
    y = m["nivel_carga"].to_numpy()
    # tamaño del efecto (d de Cohen) entre carga nominal (0) y elevada (1)
    d = {}
    for i in range(4):
        a, b = comp[y == 0, i], comp[y == 1, i]
        d[f"PC{i + 1}"] = float((b.mean() - a.mean()) / np.sqrt((a.var() + b.var()) / 2))
    sal.tabla(cargas.round(4), "pca_cargas_red", index=True)

    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
    sns.heatmap(cargas, annot=True, fmt=".2f", cmap="RdBu_r", center=0, ax=axes[0])
    axes[0].set_title("Cargas (loadings)")
    idx = np.random.default_rng(SEMILLA).choice(len(comp), size=min(15_000, len(comp)), replace=False)
    pal = sns.color_palette("Set2", 3)
    for k in (0, 1, 2):
        s = idx[y[idx] == k]
        axes[1].scatter(comp[s, 0], comp[s, 1], s=4, alpha=0.35, color=pal[k], label=info["clases"][k])
    esc = np.abs(comp[:, :2]).max() * 0.6
    for j, v in enumerate(vars4):
        axes[1].arrow(0, 0, pca.components_[0, j] * esc, pca.components_[1, j] * esc, color="black", width=0.02)
        axes[1].text(pca.components_[0, j] * esc * 1.1, pca.components_[1, j] * esc * 1.1, v, fontsize=9)
    axes[1].set_xlabel(f"PC1 ({pca.explained_variance_ratio_[0]:.1%})")
    axes[1].set_ylabel(f"PC2 ({pca.explained_variance_ratio_[1]:.1%})")
    axes[1].legend(markerscale=4)
    axes[1].set_title("Biplot PC1-PC2")
    sal.figura(fig, 2, "pca_cargas", "PCA de variables físicas: cargas y biplot por nivel de carga")

    mejor = max(d, key=lambda k: abs(d[k]))
    dom = cargas[mejor].abs().sort_values(ascending=False)
    sal.responder("\n## C2. Dominancia física en componentes principales\n")
    sal.responder("Varianza explicada: " + ", ".join(f"PC{i + 1} {v:.1%}" for i, v in enumerate(pca.explained_variance_ratio_)))
    sal.responder("\nCargas:\n\n" + cargas.round(3).to_markdown())
    sal.responder("\nSeparación nominal vs elevada (d de Cohen por componente): " + ", ".join(f"{k}: {v:+.2f}" for k, v in d.items()))
    sal.responder(
        f"\n**Respuesta:** la componente que mejor separa carga nominal de elevada es **{mejor}** "
        f"(d = {d[mejor]:+.2f}); está dominada por "
        + ", ".join(f"`{v}` ({cargas.loc[v, mejor]:+.2f})" for v in dom.index[:3])
        + "."
    )
    return {"varianza_pca": pca.explained_variance_ratio_.round(4).tolist(), "cargas": cargas.round(4).to_dict(),
            "d_cohen_nominal_vs_elevada": d, "componente_separadora": mejor}


def fase2_red(df: pd.DataFrame, info: dict, sal: Salida) -> dict:
    res = pca_red(df, info, sal)
    df = df.assign(rango_temp=pd.cut(df["temperatura_c"], [-30, 10, 15, 20, 25, 30, 35, 60]))
    t = df.groupby(["rango_temp", "es_industrial"], observed=True)["nivel_carga"].apply(lambda s: (s == 2).mean() * 100).unstack()
    t.columns = ["No industrial", "Industrial"]
    fig, axes = plt.subplots(1, 2, figsize=(13, 4))
    t.plot(kind="bar", ax=axes[0], color=["#9bbb59", "#c0504d"])
    axes[0].set_ylabel("% sobrecarga crítica")
    axes[0].set_xlabel("Temperatura (°C)")
    axes[0].tick_params(axis="x", rotation=30)
    h = df.groupby(["hora_dia", "zona"], observed=True)["consumo_kwh"].mean().unstack()
    h.plot(ax=axes[1])
    axes[1].set_xlabel("Hora del día")
    axes[1].set_ylabel("Consumo medio (kWh)")
    axes[1].legend(fontsize=8)
    sal.figura(fig, 2, "carga_temperatura_hora", "Sobrecarga crítica por temperatura y consumo por hora/zona")

    g = pd.crosstab(df["pre_2005"].map({1: "Antes de 2005", 0: "2005 o posterior"}), df["nivel_carga"], normalize="index") * 100
    g.columns = [info["clases"][c] for c in g.columns]
    fig, ax = plt.subplots(figsize=(7, 4))
    g.plot(kind="bar", stacked=True, ax=ax, color=sns.color_palette("Set2", 3))
    ax.set_ylabel("%")
    ax.set_xlabel("")
    ax.tick_params(axis="x", rotation=0)
    sal.figura(fig, 2, "clases_por_antiguedad", "Distribución del nivel de carga según año de instalación")
    return res


def fase2(caso: str, cfg: Config) -> None:
    info = CASOS[caso]
    sal = Salida(caso, info["letra"])
    sal.iniciar_fase(2)
    t0 = time.time()
    df = cargar(sal)
    log(f"Fase 2 {caso}: {len(df):,} filas")
    sal.responder(f"# Caso {info['letra']} - Fase 2 (Caracterización de variables)\n")
    caracterizacion_general(df, info, sal)
    res = info["fase2"](df, info, sal)
    sal.cerrar_fase(2, res)
    log(f"Fase 2 {caso} terminada ({time.time() - t0:.1f} s)")


# =============================================================================
# FASE 3 - Entrenamiento, épocas y resultados
# =============================================================================
def preparar(df: pd.DataFrame, info: dict, cfg: Config) -> dict:
    from sklearn.compose import ColumnTransformer
    from sklearn.model_selection import train_test_split
    from sklearn.preprocessing import OneHotEncoder, StandardScaler

    obj, num, cats = info["objetivo"], info["num"], info["cats"]
    if cfg.muestra and len(df) > cfg.muestra:
        df, _ = train_test_split(df, train_size=cfg.muestra, stratify=df[obj], random_state=SEMILLA)
    tr, tmp = train_test_split(df, test_size=0.30, stratify=df[obj], random_state=SEMILLA)
    va, te = train_test_split(tmp, test_size=0.50, stratify=tmp[obj], random_state=SEMILLA)
    pre = ColumnTransformer(
        [("num", StandardScaler(), num),
         ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cats)]
    )
    Xtr = pre.fit_transform(tr).astype(np.float32)
    Xva = pre.transform(va).astype(np.float32)
    Xte = pre.transform(te).astype(np.float32)
    nombres = [n.split("__", 1)[1] for n in pre.get_feature_names_out()]
    log(f"   train {len(tr):,} | validación {len(va):,} | prueba {len(te):,} | {Xtr.shape[1]} variables")
    return dict(tr=tr, va=va, te=te, Xtr=Xtr, Xva=Xva, Xte=Xte,
                ytr=tr[obj].to_numpy(), yva=va[obj].to_numpy(), yte=te[obj].to_numpy(),
                nombres=nombres, pre=pre, clases=np.sort(df[obj].unique()))


def entrenar_lr(X, y, cfg: Config, nombre="Regresión Logística"):
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.linear_model import LogisticRegression

    t0 = time.time()
    # tol pequeña: el optimizador sigue afinando hasta acercarse al techo de iteraciones (150-300)
    m = LogisticRegression(max_iter=cfg.iter_lr, tol=1e-7, random_state=SEMILLA)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        m.fit(X, y)
    it = int(np.max(m.n_iter_))
    info = dict(iteraciones=it, max_iter=cfg.iter_lr, convergio=it < cfg.iter_lr, segundos=round(time.time() - t0, 1))
    log(f"   {nombre}: {it} iteraciones (máx {cfg.iter_lr}), {info['segundos']} s")
    return m, info


def entrenar_xgb(Xtr, ytr, Xva, yva, cfg: Config, nombre="XGBoost"):
    import xgboost as xgb

    t0 = time.time()
    binario = len(np.unique(ytr)) == 2
    m = xgb.XGBClassifier(
        n_estimators=cfg.arboles, learning_rate=0.05, max_depth=6, subsample=0.8, colsample_bytree=0.8,
        tree_method="hist", n_jobs=-1, random_state=SEMILLA,
        eval_metric="logloss" if binario else "mlogloss", early_stopping_rounds=50,
    )
    idx = np.random.default_rng(SEMILLA).choice(len(Xtr), size=min(len(Xtr), 150_000), replace=False)
    m.fit(Xtr, ytr, eval_set=[(Xtr[idx], ytr[idx]), (Xva, yva)], verbose=False)
    ev = m.evals_result()
    clave = list(ev["validation_0"].keys())[0]
    curva = dict(train=ev["validation_0"][clave], val=ev["validation_1"][clave])
    info = dict(n_estimators_max=cfg.arboles, learning_rate=0.05, mejor_iteracion=int(m.best_iteration) + 1,
                segundos=round(time.time() - t0, 1))
    log(f"   {nombre}: mejor árbol {info['mejor_iteracion']} de máx {cfg.arboles}, {info['segundos']} s")
    return m, info, curva


def entrenar_nn(Xtr, ytr, Xva, yva, clases, cfg: Config, epocas_min=50, paciencia=15):
    """Red neuronal (backpropagation, Adam). Una llamada a partial_fit = 1 época completa."""
    from sklearn.metrics import log_loss
    from sklearn.neural_network import MLPClassifier

    t0 = time.time()
    nn = MLPClassifier(hidden_layer_sizes=(128, 64, 32), activation="relu", solver="adam",
                       learning_rate_init=1e-3, batch_size=512, alpha=1e-5, random_state=SEMILLA)
    rng = np.random.default_rng(SEMILLA)
    idx = rng.choice(len(Xtr), size=min(len(Xtr), 150_000), replace=False)
    hist = {"epoca": [], "train_loss": [], "val_loss": []}
    mejor, mejor_ep, mejor_val = None, 0, np.inf
    for ep in range(1, cfg.epocas_max + 1):
        if ep == 1:
            nn.partial_fit(Xtr, ytr, classes=clases)
        else:
            nn.partial_fit(Xtr, ytr)
        tl = log_loss(ytr[idx], nn.predict_proba(Xtr[idx]), labels=clases)
        vl = log_loss(yva, nn.predict_proba(Xva), labels=clases)
        hist["epoca"].append(ep)
        hist["train_loss"].append(float(tl))
        hist["val_loss"].append(float(vl))
        if vl < mejor_val - 1e-5:
            mejor, mejor_ep, mejor_val = copy.deepcopy(nn), ep, vl
        if ep % 10 == 0 or ep == 1:
            log(f"   Red Neuronal época {ep:3d}: train_loss={tl:.4f} val_loss={vl:.4f}")
        if ep >= epocas_min and ep - mejor_ep >= paciencia:
            log(f"   Red Neuronal: paro temprano en época {ep} (val_loss sin mejorar {paciencia} épocas)")
            break
    div = epoca_divergencia(hist)
    info = dict(epocas_entrenadas=len(hist["epoca"]), epoca_optima=mejor_ep, val_loss_optima=float(mejor_val),
                epoca_divergencia=div, arquitectura="128-64-32 ReLU, Adam lr=0.001, batch 512",
                segundos=round(time.time() - t0, 1))
    log(f"   Red Neuronal: época óptima {mejor_ep}, divergencia {div}, {info['segundos']} s")
    return mejor, info, hist


def epoca_divergencia(hist: dict, tolerancia: float = 0.01) -> int | None:
    """Época en que empieza el sobreajuste: la de val_loss mínima, si después val_loss termina
    al menos `tolerancia` (1 %) por encima de ese mínimo mientras train_loss sigue bajando."""
    tl, vl = np.array(hist["train_loss"]), np.array(hist["val_loss"])
    i = int(vl.argmin())
    if i < len(vl) - 1 and vl[-1] > vl[i] * (1 + tolerancia) and tl[-1] < tl[i]:
        return int(hist["epoca"][i])
    return None


def graficar_curvas(curva_xgb: dict, hist_nn: dict, info_nn: dict, sal: Salida, titulo_extra="") -> None:
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.2))
    axes[0].plot(hist_nn["epoca"], hist_nn["train_loss"], label="train_loss")
    axes[0].plot(hist_nn["epoca"], hist_nn["val_loss"], label="val_loss")
    axes[0].axvline(info_nn["epoca_optima"], color="green", ls="--", label=f"óptima ({info_nn['epoca_optima']})")
    if info_nn["epoca_divergencia"]:
        axes[0].axvline(info_nn["epoca_divergencia"], color="red", ls=":", label=f"divergencia ({info_nn['epoca_divergencia']})")
    axes[0].axvline(50, color="gray", ls="-.", lw=0.8, label="mínimo 50 épocas")
    axes[0].set_xlabel("Época")
    axes[0].set_ylabel("Log-loss")
    axes[0].set_title("Red Neuronal (backpropagation)")
    axes[0].legend(fontsize=8)
    n = range(1, len(curva_xgb["train"]) + 1)
    axes[1].plot(n, curva_xgb["train"], label="train")
    axes[1].plot(n, curva_xgb["val"], label="validación")
    axes[1].set_xlabel("Número de árboles")
    axes[1].set_ylabel("Log-loss")
    axes[1].set_title("XGBoost (learning_rate = 0.05)")
    axes[1].legend(fontsize=8)
    sal.figura(fig, 3, "curvas_entrenamiento", f"Curvas de pérdida por época / árbol{titulo_extra}")


def matrices_confusion(y, preds: dict, nombres_clase: dict, sal: Salida, titulo: str, nombre: str) -> None:
    from sklearn.metrics import confusion_matrix

    etiquetas = sorted(nombres_clase)
    fig, axes = plt.subplots(1, len(preds), figsize=(5 * len(preds), 4.2))
    for ax, (mod, p) in zip(np.atleast_1d(axes), preds.items()):
        cm = confusion_matrix(y, p, labels=etiquetas, normalize="true")
        sns.heatmap(cm, annot=True, fmt=".2%", cmap="Blues", ax=ax, cbar=False,
                    xticklabels=[nombres_clase[e] for e in etiquetas], yticklabels=[nombres_clase[e] for e in etiquetas])
        ax.set_title(mod)
        ax.set_xlabel("Predicción")
        ax.set_ylabel("Real")
    sal.figura(fig, 3, nombre, titulo)


def importancia_xgb(m, nombres, sal: Salida, top=15) -> pd.Series:
    imp = pd.Series(m.get_booster().get_score(importance_type="gain"))
    imp.index = [nombres[int(k[1:])] for k in imp.index]
    imp = (imp / imp.sum()).sort_values(ascending=False)
    fig, ax = plt.subplots(figsize=(8, 5))
    imp.head(top).iloc[::-1].plot(kind="barh", ax=ax, color="#4f81bd")
    ax.set_xlabel("Importancia relativa (ganancia)")
    sal.figura(fig, 3, "importancia_xgb", f"Top {top} variables más importantes en XGBoost")
    sal.tabla(imp.rename("importancia").to_frame(), "importancia_xgb", index=True)
    return imp


def tabla_metricas_multiclase(y, probas: dict) -> pd.DataFrame:
    from sklearn.metrics import accuracy_score, f1_score, log_loss, precision_score, recall_score

    filas = []
    for mod, p in probas.items():
        pred = p.argmax(1)
        filas.append(dict(modelo=mod, accuracy=accuracy_score(y, pred), f1_macro=f1_score(y, pred, average="macro"),
                          precision_macro=precision_score(y, pred, average="macro", zero_division=0),
                          recall_macro=recall_score(y, pred, average="macro"), log_loss=log_loss(y, p)))
    return pd.DataFrame(filas).round(4)


def entrenar_tres(P: dict, cfg: Config, sal: Salida) -> tuple[dict, dict, dict]:
    log("   Entrenando Regresión Logística ...")
    lr, i_lr = entrenar_lr(P["Xtr"], P["ytr"], cfg)
    log("   Entrenando XGBoost ...")
    xg, i_xg, curva = entrenar_xgb(P["Xtr"], P["ytr"], P["Xva"], P["yva"], cfg)
    log("   Entrenando Red Neuronal ...")
    nn, i_nn, hist = entrenar_nn(P["Xtr"], P["ytr"], P["Xva"], P["yva"], P["clases"], cfg)
    graficar_curvas(curva, hist, i_nn, sal)
    pd.DataFrame(hist).to_csv(sal.dir_tab / "historial_red_neuronal.csv", index=False)
    modelos = {"Regresión Logística": lr, "XGBoost": xg, "Red Neuronal": nn}
    probas = {k: m.predict_proba(P["Xte"]) for k, m in modelos.items()}
    info = {"Regresión Logística": i_lr, "XGBoost": i_xg, "Red Neuronal": i_nn}
    return modelos, probas, info


def responder_entrenamiento(info: dict, sal: Salida) -> None:
    lr, xg, nn = info["Regresión Logística"], info["XGBoost"], info["Red Neuronal"]
    sal.responder("## Épocas y criterios de convergencia\n")
    sal.responder(f"- **Regresión Logística:** {lr['iteraciones']} iteraciones (máx_iter = {lr['max_iter']}; "
                  f"{'convergió' if lr['convergio'] else 'alcanzó el máximo'}).")
    sal.responder(f"- **XGBoost:** techo de {xg['n_estimators_max']} árboles, learning_rate = 0.05; "
                  f"mejor número de árboles por validación = {xg['mejor_iteracion']}.")
    sal.responder(f"- **Red Neuronal:** {nn['arquitectura']}; {nn['epocas_entrenadas']} épocas entrenadas "
                  f"(mínimo 50); época óptima (mínimo val_loss) = {nn['epoca_optima']}.\n")


# ----------------------------------------------------------------------------- Caso A
def fase3_fraude(df: pd.DataFrame, info: dict, cfg: Config, sal: Salida) -> dict:
    from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score

    P = preparar(df, info, cfg)
    modelos, probas, inf = entrenar_tres(P, cfg, sal)
    p1 = {k: v[:, 1] for k, v in probas.items()}
    y = P["yte"]
    res = {"entrenamiento": inf}
    sal.responder(f"# Caso A - Fase 3 (Detección de fraude)\n")
    sal.responder(f"Muestra de modelado: {len(P['tr']) + len(P['va']) + len(P['te']):,} transacciones "
                  f"(70 % entrenamiento, 15 % validación, 15 % prueba; estratificado).\n")
    responder_entrenamiento(inf, sal)

    # Métricas generales
    met = pd.DataFrame([dict(modelo=k, pr_auc=average_precision_score(y, p), roc_auc=roc_auc_score(y, p))
                        for k, p in p1.items()]).round(4)

    # ---- A1: umbral operativo
    filas = []
    pos, neg = y == 1, y == 0
    for mod, p in p1.items():
        for t in np.round(np.arange(0.01, 1.0, 0.01), 2):
            pred = p >= t
            tp, fp = int((pred & pos).sum()), int((pred & neg).sum())
            filas.append(dict(modelo=mod, umbral=t, recall=tp / pos.sum(), fpr=fp / neg.sum(),
                              precision=tp / max(tp + fp, 1)))
    umb = pd.DataFrame(filas)
    sal.tabla(umb.round(4), "umbrales")
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.2), sharey=False)
    for ax, mod in zip(axes, p1):
        d = umb[umb["modelo"] == mod]
        ax.plot(d["umbral"], d["recall"], label="Recall (fraude capturado)")
        ax.plot(d["umbral"], d["fpr"] * 10, label="FPR x10 (legítimos bloqueados)")
        ax.axhline(0.80, color="green", ls="--", lw=1)
        ax.axhline(0.15, color="red", ls="--", lw=1)
        for t in (0.65, 0.82):
            ax.axvline(t, color="gray", ls=":", lw=1)
        ax.set_title(mod)
        ax.set_xlabel("Umbral de probabilidad")
        ax.set_ylim(0, 1.02)
    axes[0].legend(fontsize=8)
    sal.figura(fig, 3, "umbral_operativo", "Recall y FPR según el umbral (meta: recall >= 80 % y FPR < 1.5 %)")

    sal.responder("## A1. Optimización de umbral operativo\n")
    sal.responder(umb[umb["umbral"].isin([0.5, 0.65, 0.82])].round(4).to_markdown(index=False))
    a1 = {}
    for mod in p1:
        d = umb[umb["modelo"] == mod]
        ok = d[(d["recall"] >= 0.80) & (d["fpr"] < 0.015)]
        if len(ok):
            r = ok.sort_values(["fpr", "umbral"], ascending=[True, False]).iloc[0]
            a1[mod] = dict(cumple=True, umbral=float(r["umbral"]), recall=float(r["recall"]), fpr=float(r["fpr"]),
                           rango=[float(ok["umbral"].min()), float(ok["umbral"].max())])
            sal.responder(f"- **{mod}:** cumple con umbrales entre {ok['umbral'].min():.2f} y {ok['umbral'].max():.2f}; "
                          f"recomendado {r['umbral']:.2f} → recall {r['recall']:.2%}, FPR {r['fpr']:.2%}, precisión {r['precision']:.2%}.")
        else:
            r1 = d[d["recall"] >= 0.80].sort_values("fpr").head(1)
            r2 = d[d["fpr"] < 0.015].sort_values("recall", ascending=False).head(1)
            a1[mod] = dict(cumple=False)
            txt = f"- **{mod}:** ningún umbral cumple ambas metas."
            if len(r1):
                txt += f" Con recall ≥ 80 % (umbral {r1['umbral'].iloc[0]:.2f}) el FPR es {r1['fpr'].iloc[0]:.2%}."
            if len(r2):
                txt += f" Con FPR < 1.5 % (umbral {r2['umbral'].iloc[0]:.2f}) el recall máximo es {r2['recall'].iloc[0]:.2%}."
            sal.responder(txt)
    res["A1"] = a1

    # ---- A2: no linealidad (PR-AUC) e interacciones
    mcc_tasa = P["tr"].groupby("categoria_mcc", observed=True)["is_fraud"].mean().sort_values(ascending=False)
    mcc_riesgo = list(mcc_tasa.index[:2])
    p90 = float(P["tr"]["monto"].quantile(0.90))

    def banderas(d: pd.DataFrame) -> np.ndarray:
        a = (d["monto"] >= p90).to_numpy(np.float32)
        b = d["es_madrugada"].to_numpy(np.float32)
        c = d["categoria_mcc"].isin(mcc_riesgo).to_numpy(np.float32)
        return np.column_stack([a, b, c, a * b, a * c, b * c, a * b * c])

    lr_int, _ = entrenar_lr(np.hstack([P["Xtr"], banderas(P["tr"])]), P["ytr"], cfg, "RL + interacciones")
    p_int = lr_int.predict_proba(np.hstack([P["Xte"], banderas(P["te"])]))[:, 1]
    met = pd.concat([met, pd.DataFrame([dict(modelo="RL + interacciones", pr_auc=average_precision_score(y, p_int),
                                             roc_auc=roc_auc_score(y, p_int))]).round(4)], ignore_index=True)
    sal.tabla(met, "metricas")

    fig, ax = plt.subplots(figsize=(7, 5))
    for mod, p in {**p1, "RL + interacciones": p_int}.items():
        pr, rc, _ = precision_recall_curve(y, p)
        ax.plot(rc, pr, label=f"{mod} (PR-AUC {average_precision_score(y, p):.3f})",
                ls="--" if mod == "RL + interacciones" else "-")
    ax.axhline(y.mean(), color="gray", ls=":", label=f"azar ({y.mean():.3f})")
    ax.set_xlabel("Recall")
    ax.set_ylabel("Precisión")
    ax.legend(fontsize=8)
    sal.figura(fig, 3, "curvas_pr", "Curvas Precision-Recall en el conjunto de prueba")

    tr = P["tr"].assign(monto_alto=(P["tr"]["monto"] >= p90).astype(int),
                        mcc_alto_riesgo=P["tr"]["categoria_mcc"].isin(mcc_riesgo).astype(int))
    combo = tr.groupby(["monto_alto", "es_madrugada", "mcc_alto_riesgo"])["is_fraud"].agg(["mean", "size"]).reset_index()
    combo["lift"] = combo["mean"] / tr["is_fraud"].mean()
    combo = combo.rename(columns={"mean": "tasa_fraude", "size": "n"}).round(4)
    sal.tabla(combo, "interacciones_tasa_fraude")

    # Interacciones SHAP de XGBoost (nativo de xgboost, sin librerías extra)
    import xgboost as xgb

    xg = modelos["XGBoost"]
    n = min(3000, len(P["Xte"]))
    inter = xg.get_booster().predict(xgb.DMatrix(P["Xte"][:n]), pred_interactions=True,
                                     iteration_range=(0, xg.best_iteration + 1))
    M = np.abs(inter[:, :-1, :-1]).mean(0) * 2
    np.fill_diagonal(M, 0)
    iu = np.triu_indices_from(M, k=1)
    orden = np.argsort(M[iu])[::-1][:10]
    pares = pd.DataFrame({"interaccion": [f"{P['nombres'][iu[0][k]]} × {P['nombres'][iu[1][k]]}" for k in orden],
                          "shap_medio_abs": M[iu][orden]})
    sal.tabla(pares.round(5), "interacciones_shap_xgb")
    fig, axes = plt.subplots(1, 2, figsize=(15, 4.8), gridspec_kw={"width_ratios": [1.3, 1]})
    pares.iloc[::-1].plot(kind="barh", x="interaccion", y="shap_medio_abs", ax=axes[0], legend=False, color="#8064a2")
    axes[0].set_xlabel("|valor SHAP de interacción| medio")
    axes[0].set_ylabel("")
    axes[0].set_title("Top 10 interacciones aprendidas por XGBoost")
    etiquetas = [f"M{a}-N{b}-R{c}" for a, b, c in combo[["monto_alto", "es_madrugada", "mcc_alto_riesgo"]].to_numpy()]
    axes[1].bar(etiquetas, combo["tasa_fraude"] * 100, color="#c0504d")
    axes[1].set_ylabel("% fraude")
    axes[1].set_title("M=monto alto, N=madrugada, R=MCC riesgo")
    axes[1].tick_params(axis="x", rotation=45)
    sal.figura(fig, 3, "interacciones", "Interacciones que explican la brecha no lineal")
    imp = importancia_xgb(xg, P["nombres"], sal)

    m = met.set_index("modelo")["pr_auc"]
    brecha = m["XGBoost"] - m["Regresión Logística"]
    cierre = (m["RL + interacciones"] - m["Regresión Logística"]) / brecha if brecha > 0 else np.nan
    sal.responder("\n## A2. No linealidad del riesgo\n")
    sal.responder(met.to_markdown(index=False))
    sal.responder(
        f"\n- PR-AUC: RL {m['Regresión Logística']:.4f} → XGBoost {m['XGBoost']:.4f} "
        f"({m['XGBoost'] - m['Regresión Logística']:+.4f}, {m['XGBoost'] / m['Regresión Logística'] - 1:+.1%}) y "
        f"Red Neuronal {m['Red Neuronal']:.4f} ({m['Red Neuronal'] - m['Regresión Logística']:+.4f}, "
        f"{m['Red Neuronal'] / m['Regresión Logística'] - 1:+.1%})."
    )
    sal.responder(f"- Monto alto = percentil 90 del entrenamiento (≥ {p90:,.2f}); MCC de alto riesgo = {', '.join(mcc_riesgo)}; madrugada = 01-05 h.")
    sal.responder(f"- Agregar las interacciones monto alto × madrugada × MCC a la RL cierra {cierre:.1%} de la brecha con XGBoost.")
    sal.responder("\nTasa de fraude por combinación:\n\n" + combo.to_markdown(index=False))
    sal.responder("\nTop interacciones SHAP de XGBoost:\n\n" + pares.round(5).to_markdown(index=False))
    res["A2"] = dict(metricas=met.to_dict("records"), cierre_brecha=float(cierre), mcc_riesgo=mcc_riesgo,
                     umbral_monto_alto=p90, top_interacciones=pares.round(5).to_dict("records"),
                     top_importancia=imp.head(10).round(4).to_dict())

    # ---- A3: ruido de etiqueta
    nn = inf["Red Neuronal"]
    sal.responder("\n## A3. Resistencia al ruido de etiqueta\n")
    if nn["epoca_divergencia"]:
        sal.responder(f"- La divergencia entre train_loss y val_loss comienza en la **época {nn['epoca_divergencia']}** "
                      f"(val_loss mínima en la época {nn['epoca_optima']}); a partir de ahí train_loss sigue bajando y val_loss sube, "
                      f"señal de que la red empieza a memorizar el ~1.5 % de etiquetas invertidas.")
    else:
        sal.responder(f"- En {nn['epocas_entrenadas']} épocas no se detectó divergencia sostenida; la val_loss mínima fue en la época "
                      f"{nn['epoca_optima']}. Aumenta --epocas-max para buscarla.")
    res["A3"] = nn
    return res


# ----------------------------------------------------------------------------- Caso B
def fase3_abandono(df: pd.DataFrame, info: dict, cfg: Config, sal: Salida) -> dict:
    from sklearn.decomposition import PCA
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import f1_score, roc_auc_score
    from sklearn.preprocessing import StandardScaler

    P = preparar(df, info, cfg)
    modelos, probas, inf = entrenar_tres(P, cfg, sal)
    y = P["yte"]
    nombres_clase = info["clases"]
    met = tabla_metricas_multiclase(y, probas)
    sal.tabla(met, "metricas")
    preds = {k: v.argmax(1) for k, v in probas.items()}
    matrices_confusion(y, preds, nombres_clase, sal, "Matrices de confusión normalizadas (prueba)", "confusion")
    imp = importancia_xgb(modelos["XGBoost"], P["nombres"], sal)
    sal.responder("# Caso B - Fase 3 (Abandono de clientes)\n")
    responder_entrenamiento(inf, sal)
    sal.responder("## Métricas en prueba\n")
    sal.responder(met.to_markdown(index=False))
    res = {"entrenamiento": inf, "metricas": met.to_dict("records")}

    # ---- B1: Riesgo Medio (1) vs Riesgo Alto (2)
    tr = P["tr"]
    sub = tr[tr["riesgo_abandono"].isin([1, 2])]
    yb = (sub["riesgo_abandono"] == 2).astype(int)
    s01 = tr[tr["riesgo_abandono"].isin([0, 1])]
    y01 = (s01["riesgo_abandono"] == 1).astype(int)
    filas = []
    for c in info["num"]:
        auc12 = roc_auc_score(yb, sub[c])
        auc01 = roc_auc_score(y01, s01[c])
        filas.append(dict(variable=c, auc_medio_vs_alto=auc12, poder_medio_vs_alto=abs(auc12 - 0.5) * 2,
                          auc_bajo_vs_medio=auc01, poder_bajo_vs_medio=abs(auc01 - 0.5) * 2))
    disc = pd.DataFrame(filas).sort_values("poder_medio_vs_alto", ascending=False).round(4)
    sal.tabla(disc, "discriminacion_medio_vs_alto")
    vars4 = ["tasa_rebote", "duracion_promedio_sesion", "dias_envio", "tasa_devoluciones"]
    esc4 = StandardScaler().fit(sub[vars4])
    lr4 = LogisticRegression(max_iter=cfg.iter_lr).fit(esc4.transform(sub[vars4]), yb)
    coef = pd.Series(lr4.coef_[0], index=vars4).sort_values(key=np.abs, ascending=False)
    te12 = P["te"][P["te"]["riesgo_abandono"].isin([1, 2])]
    auc4 = roc_auc_score((te12["riesgo_abandono"] == 2).astype(int), lr4.predict_proba(esc4.transform(te12[vars4]))[:, 1])
    fig, axes = plt.subplots(1, 2, figsize=(14, 4.5))
    d = disc.head(12).iloc[::-1]
    axes[0].barh(d["variable"], d["poder_medio_vs_alto"], color=["#c0504d" if v in vars4 else "#4f81bd" for v in d["variable"]])
    axes[0].set_xlabel("Poder discriminante |2·AUC − 1|")
    axes[0].set_title("Riesgo Medio (1) vs Riesgo Alto (2)")
    coef.iloc[::-1].plot(kind="barh", ax=axes[1], color="#9bbb59")
    axes[1].axvline(0, color="black", lw=0.8)
    axes[1].set_xlabel("Coeficiente estandarizado (→ más riesgo alto)")
    axes[1].set_title(f"RL con las 4 variables (AUC prueba {auc4:.3f})")
    sal.figura(fig, 3, "deteccion_temprana", "Variables que discriminan Riesgo Medio de Riesgo Alto")
    sal.responder("\n## B1. Detección temprana de transición (Clase 1 → Clase 2)\n")
    sal.responder(disc[disc["variable"].isin(vars4)].to_markdown(index=False))
    sal.responder(f"\n- Coeficientes estandarizados (RL sólo con las 4 variables, AUC prueba = {auc4:.3f}): "
                  + ", ".join(f"`{k}` {v:+.3f}" for k, v in coef.items()))
    sal.responder("- Variables con mayor poder discriminante en general: " + ", ".join(f"`{v}`" for v in disc["variable"].head(5)))
    res["B1"] = dict(discriminacion=disc.to_dict("records"), coef_4_vars=coef.round(4).to_dict(), auc_4_vars=float(auc4))

    # ---- B2: PCA (5 componentes sobre variables de comportamiento)
    k = len(info["num"])
    pca = PCA(n_components=k, random_state=SEMILLA).fit(P["Xtr"][:, :k])
    var = pca.explained_variance_ratio_
    Ztr, Zva, Zte = (pca.transform(X[:, :k])[:, :5] for X in (P["Xtr"], P["Xva"], P["Xte"]))
    lr5, _ = entrenar_lr(Ztr, P["ytr"], cfg, "RL (5 PCs)")
    xg5, _, _ = entrenar_xgb(Ztr, P["ytr"], Zva, P["yva"], cfg, "XGBoost (5 PCs)")
    f1 = {
        ("Regresión Logística", "completo"): f1_score(y, preds["Regresión Logística"], average="macro"),
        ("XGBoost", "completo"): f1_score(y, preds["XGBoost"], average="macro"),
        ("Regresión Logística", "5 PCs"): f1_score(y, lr5.predict(Zte), average="macro"),
        ("XGBoost", "5 PCs"): f1_score(y, xg5.predict(Zte), average="macro"),
    }
    t = pd.DataFrame([dict(modelo=mo, f1_completo=f1[(mo, "completo")], f1_5pcs=f1[(mo, "5 PCs")],
                           degradacion=f1[(mo, "completo")] - f1[(mo, "5 PCs")],
                           degradacion_pct=(f1[(mo, "completo")] - f1[(mo, "5 PCs")]) / f1[(mo, "completo")])
                      for mo in ("Regresión Logística", "XGBoost")]).round(4)
    sal.tabla(t, "pca_f1")
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.2))
    axes[0].bar(range(1, k + 1), var * 100, color=["#c0504d"] * 5 + ["#4f81bd"] * (k - 5))
    axes[0].plot(range(1, k + 1), np.cumsum(var) * 100, marker="o", color="black", label="acumulada")
    axes[0].set_xlabel("Componente principal")
    axes[0].set_ylabel("% varianza")
    axes[0].legend()
    x = np.arange(2)
    axes[1].bar(x - 0.2, t["f1_completo"], 0.4, label="Todas las variables")
    axes[1].bar(x + 0.2, t["f1_5pcs"], 0.4, label="Solo 5 PCs")
    axes[1].set_xticks(x, t["modelo"])
    axes[1].set_ylabel("Macro F1")
    axes[1].legend()
    sal.figura(fig, 3, "pca_espacio_latente", "Varianza explicada por PCA y Macro F1 con 5 componentes")
    sal.responder("\n## B2. Impacto del espacio latente (PCA)\n")
    sal.responder(f"- Los primeros 5 componentes explican **{var[:5].sum():.2%}** de la varianza "
                  f"({', '.join(f'{v:.1%}' for v in var[:5])}).\n")
    sal.responder(t.to_markdown(index=False))
    res["B2"] = dict(varianza_5=float(var[:5].sum()), varianza=var.round(4).tolist(), f1=t.to_dict("records"))

    # ---- B3: falsos negativos en abandono alto por canal
    te = P["te"].reset_index(drop=True)
    alto = (y == 2)
    filas = []
    for mod, p in preds.items():
        d = pd.DataFrame({"canal": te["canal_adquisicion"].astype(str), "fn": (p != 2)})[alto]
        g = d.groupby("canal")["fn"].agg(["mean", "size"]).reset_index()
        g["modelo"] = mod
        filas.append(g)
    fn = pd.concat(filas).rename(columns={"mean": "tasa_fn", "size": "n_riesgo_alto"}).round(4)
    sal.tabla(fn, "falsos_negativos_canal")
    piv = fn.pivot(index="canal", columns="modelo", values="tasa_fn")
    fig, ax = plt.subplots(figsize=(9, 4.2))
    (piv * 100).plot(kind="bar", ax=ax)
    ax.set_ylabel("% falsos negativos en Riesgo Alto")
    ax.set_xlabel("Canal de adquisición")
    ax.tick_params(axis="x", rotation=0)
    sal.figura(fig, 3, "falsos_negativos_canal", "Tasa de falsos negativos en Riesgo Alto por canal")
    sal.responder("\n## B3. Segmentación por canal de adquisición\n")
    sal.responder((piv * 100).round(2).to_markdown())
    reales = piv.drop(index="desconocido", errors="ignore")  # 'desconocido' = canal nulo en la BD
    for mod in reales.columns:
        sal.responder(f"- {mod}: mayor tasa de FN en **{reales[mod].idxmax()}** ({reales[mod].max():.2%}).")
    res["B3"] = fn.to_dict("records")
    res["top_importancia"] = imp.head(10).round(4).to_dict()
    return res


# ----------------------------------------------------------------------------- Caso C
def fase3_red(df: pd.DataFrame, info: dict, cfg: Config, sal: Salida) -> dict:
    from scipy.stats import chi2_contingency
    from sklearn.metrics import precision_score, recall_score

    P = preparar(df, info, cfg)
    modelos, probas, inf = entrenar_tres(P, cfg, sal)
    y = P["yte"]
    met = tabla_metricas_multiclase(y, probas)
    sal.tabla(met, "metricas")
    preds = {k: v.argmax(1) for k, v in probas.items()}
    matrices_confusion(y, preds, info["clases"], sal, "Matrices de confusión normalizadas (prueba)", "confusion")
    imp = importancia_xgb(modelos["XGBoost"], P["nombres"], sal)
    sal.responder("# Caso C - Fase 3 (Estabilidad de red eléctrica)\n")
    responder_entrenamiento(inf, sal)
    sal.responder("## Métricas en prueba\n")
    sal.responder(met.to_markdown(index=False))
    res = {"entrenamiento": inf, "metricas": met.to_dict("records")}

    # ---- C1: sobrecarga crítica con T > 30 °C en zonas industriales
    te = P["te"].reset_index(drop=True)
    mask = ((te["temperatura_c"] > 30) & (te["es_industrial"] == 1)).to_numpy()
    filas = []
    for mod, p in preds.items():
        for nombre, mk in (("T>30 °C e industrial", mask), ("Todo el conjunto de prueba", np.ones_like(mask))):
            yt, yp = (y[mk] == 2), (p[mk] == 2)
            filas.append(dict(modelo=mod, subconjunto=nombre, n=int(mk.sum()), eventos_clase2=int(yt.sum()),
                              recall=recall_score(yt, yp, zero_division=0), precision=precision_score(yt, yp, zero_division=0)))
    c1 = pd.DataFrame(filas).round(4)
    sal.tabla(c1, "sobrecarga_critica_t30_industrial")
    fig, ax = plt.subplots(figsize=(9, 4.2))
    d = c1[c1["subconjunto"] == "T>30 °C e industrial"].set_index("modelo")[["recall", "precision"]]
    (d * 100).plot(kind="bar", ax=ax, color=["#c0504d", "#4f81bd"])
    ax.set_ylabel("%")
    ax.set_xlabel("")
    ax.tick_params(axis="x", rotation=0)
    ax.set_ylim(0, 105)
    for cont in ax.containers:
        ax.bar_label(cont, fmt="%.1f", fontsize=8)
    sal.figura(fig, 3, "sobrecarga_t30_industrial", "Recall y precisión en Sobrecarga Crítica (T > 30 °C, zonas industriales)")
    nnr = c1[(c1["modelo"] == "Red Neuronal") & (c1["subconjunto"] == "T>30 °C e industrial")].iloc[0]
    sal.responder("\n## C1. Anticipación de sobrecarga crítica\n")
    sal.responder(c1.to_markdown(index=False))
    sal.responder(f"\n**Respuesta:** con T > 30 °C en zonas industriales ({int(nnr['n']):,} lecturas de prueba, "
                  f"{int(nnr['eventos_clase2']):,} sobrecargas), la Red Neuronal logra recall **{nnr['recall']:.2%}** "
                  f"y precisión **{nnr['precision']:.2%}** en la Clase 2.")
    res["C1"] = c1.to_dict("records")

    # ---- C3: vulnerabilidad por infraestructura
    filas = []
    grupo = te["pre_2005"].map({1: "Antes de 2005", 0: "2005 o posterior"})
    for mod, p in preds.items():
        for g in ("Antes de 2005", "2005 o posterior"):
            mk = (grupo == g).to_numpy()
            filas.append(dict(modelo=mod, grupo=g, n=int(mk.sum()), tasa_error=float((p[mk] != y[mk]).mean())))
    err = pd.DataFrame(filas).round(4)
    frec = df.groupby("pre_2005")["nivel_carga"].apply(lambda s: (s == 2).mean())
    tabla = pd.crosstab(df["pre_2005"], df["nivel_carga"] == 2)
    chi2, pval, _, _ = chi2_contingency(tabla)
    sal.tabla(err, "error_por_antiguedad")
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.2))
    err.pivot(index="modelo", columns="grupo", values="tasa_error").mul(100).plot(kind="bar", ax=axes[0])
    axes[0].set_ylabel("% error de clasificación")
    axes[0].set_xlabel("")
    axes[0].tick_params(axis="x", rotation=0)
    axes[1].bar(["Antes de 2005", "2005 o posterior"], [frec.get(1, 0) * 100, frec.get(0, 0) * 100], color=["#c0504d", "#9bbb59"])
    axes[1].set_ylabel("% eventos de Sobrecarga Crítica")
    axes[1].set_title(f"χ² = {chi2:,.1f}, p = {pval:.2e}")
    sal.figura(fig, 3, "vulnerabilidad_infraestructura", "Error de clasificación y eventos críticos según antigüedad")
    sal.responder("\n## C3. Vulnerabilidad por infraestructura\n")
    sal.responder(err.to_markdown(index=False))
    sal.responder(f"\n- Frecuencia de Sobrecarga Crítica: antes de 2005 = **{frec.get(1, 0):.2%}**, "
                  f"2005 o posterior = **{frec.get(0, 0):.2%}** (χ² = {chi2:,.1f}, p = {pval:.2e}; "
                  f"{'diferencia significativa' if pval < 0.05 else 'sin diferencia significativa'} al 5 %).")
    res["C3"] = dict(error=err.to_dict("records"), frecuencia_clase2={"antes_2005": float(frec.get(1, 0)),
                     "moderna": float(frec.get(0, 0))}, chi2=float(chi2), p_valor=float(pval))
    res["top_importancia"] = imp.head(10).round(4).to_dict()
    return res


def fase3(caso: str, cfg: Config) -> None:
    info = CASOS[caso]
    sal = Salida(caso, info["letra"])
    sal.iniciar_fase(3)
    t0 = time.time()
    df = cargar(sal)
    log(f"Fase 3 {caso}: {len(df):,} filas disponibles (muestra de modelado: {cfg.muestra or 'todas'})")
    res = info["fase3"](df, info, cfg, sal)
    res["segundos_totales"] = round(time.time() - t0, 1)
    sal.cerrar_fase(3, res)
    log(f"Fase 3 {caso} terminada ({time.time() - t0:.1f} s)")


# =============================================================================
# Definición de los casos
# =============================================================================
CASOS = {
    "fraude": dict(
        letra="A", etl=etl_fraude, fase2=fase2_fraude, fase3=fase3_fraude, objetivo="is_fraud",
        clases={0: "Legítima", 1: "Fraude"},
        num=["log_monto", "monto_faltante", "intentos_pin", "hora", "dia_semana", "mes", "edad", "log_ingreso",
             "score_buro", "antiguedad_meses", "riesgo_historico", "log_ratio_monto_ingreso"],
        cats=["moneda", "dispositivo", "segmento", "categoria_mcc", "pais"],
    ),
    "abandono": dict(
        letra="B", etl=etl_abandono, fase2=fase2_abandono, fase3=fase3_abandono, objetivo="riesgo_abandono",
        clases={0: "Riesgo Bajo", 1: "Riesgo Medio", 2: "Riesgo Alto"},
        num=["edad", "suscripcion_prime", "n_sesiones", "duracion_promedio_sesion", "paginas_promedio", "tasa_rebote",
             "pct_movil", "sin_sesiones", "n_ordenes", "gasto_total", "ticket_promedio", "dias_envio",
             "dias_envio_max", "tasa_devoluciones", "calificacion_promedio", "sin_ordenes"],
        cats=["canal_adquisicion"],
    ),
    "red": dict(
        letra="C", etl=etl_red, fase2=fase2_red, fase3=fase3_red, objetivo="nivel_carga",
        clases={0: "Nominal", 1: "Elevada", 2: "Sobrecarga Crítica"},
        num=["voltaje_v", "corriente_a", "factor_potencia", "temperatura_c", "humedad_pct", "velocidad_viento",
             "hora_dia", "dia_semana", "mes", "capacidad_mw", "antiguedad_anios"],
        cats=["zona"],
    ),
}


def main() -> None:
    ap = argparse.ArgumentParser(description="Proyecto Parcial 2 - Extracción de Conocimiento en BD")
    ap.add_argument("--caso", choices=[*CASOS, "todos"], default="todos")
    ap.add_argument("--fase", choices=["1", "2", "3", "todas"], default="todas")
    ap.add_argument("--datos", type=Path, default=BASE / "data", help="carpeta con los .db (por defecto data/)")
    ap.add_argument("--muestra", type=int, default=600_000,
                    help="registros usados en la fase 3 (0 = todos). Bájalo si tu equipo tiene poca RAM")
    ap.add_argument("--epocas-max", type=int, default=150, help="techo de épocas de la red neuronal (mínimo 50)")
    ap.add_argument("--arboles", type=int, default=1000, help="techo de árboles de XGBoost (800-1000)")
    ap.add_argument("--iter-lr", type=int, default=300, help="iteraciones máximas de la RL (150-300)")
    a = ap.parse_args()
    if a.epocas_max < 50:
        ap.error("--epocas-max debe ser al menos 50 (requisito del proyecto)")
    if not 800 <= a.arboles <= 1000:
        log("AVISO: el proyecto pide un techo de 800 a 1000 árboles.")
    if not 150 <= a.iter_lr <= 300:
        log("AVISO: el proyecto pide entre 150 y 300 iteraciones máximas para la RL.")
    cfg = Config(datos=a.datos.resolve(), muestra=a.muestra, epocas_max=a.epocas_max, arboles=a.arboles, iter_lr=a.iter_lr)

    casos = list(CASOS) if a.caso == "todos" else [a.caso]
    fases = ["1", "2", "3"] if a.fase == "todas" else [a.fase]
    t0 = time.time()
    for caso in casos:
        for f in fases:
            log(f"========== Caso {CASOS[caso]['letra']} ({caso}) - Fase {f} ==========")
            {"1": fase1, "2": fase2, "3": fase3}[f](caso, cfg)
    log(f"Listo en {time.time() - t0:.1f} s. Resultados en {BASE / 'salidas'}")


if __name__ == "__main__":
    main()
