"""
DIAGNOS · motor de análisis
---------------------------
Este archivo contiene toda la "inteligencia" de la aplicación, separada de la parte visual (app.py).
Sigue los 5 pasos del enunciado:
  1. cargar()            -> se introducen los datos
  2. limpiar()           -> control de calidad del dato
  3. indicadores()       -> cálculo de los 10 KPIs
  4. buscar_focos()      -> cruza variables y detecta dónde se concentran los problemas
  5. diagnosticar()      -> hipótesis (con nivel de evidencia), límites y plan de acción priorizado
"""
import re
import unicodedata
from itertools import combinations

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# 0. CONFIGURACIÓN
# ---------------------------------------------------------------------------
COLUMNAS = ["ID_Empleado", "Departamento", "Sede", "Nivel", "Genero", "Edad", "Fecha_Alta", "Estado",
            "Fecha_Baja", "Motivo_Salida", "Tipo_Contrato", "Modalidad", "Turno", "Responsable",
            "Salario_Anual", "Horas_Extra_Mes", "Dias_Absentismo", "Episodios_Ausencia", "Desempeno",
            "Horas_Formacion", "Engagement", "Recomendaria_0_10", "Promocion_2_Anios"]
TEXTO = ["Departamento", "Sede", "Nivel", "Genero", "Estado", "Motivo_Salida", "Tipo_Contrato",
         "Modalidad", "Turno", "Responsable", "Promocion_2_Anios"]
NUMEROS = ["Edad", "Salario_Anual", "Horas_Extra_Mes", "Dias_Absentismo", "Episodios_Ausencia",
           "Desempeno", "Horas_Formacion", "Engagement", "Recomendaria_0_10"]
FECHAS = ["Fecha_Alta", "Fecha_Baja"]
RANGOS = {"Edad": (18, 70), "Salario_Anual": (1, 500000), "Horas_Extra_Mes": (0, 100),
          "Dias_Absentismo": (0, 365), "Episodios_Ausencia": (0, 100), "Desempeno": (0, 10),
          "Horas_Formacion": (0, 500), "Engagement": (0, 10), "Recomendaria_0_10": (0, 10)}
DIAS_LABORABLES = 220
MUESTRA_MIN = 10        # por debajo: no se concluye
MUESTRA_PRUDENTE = 30   # por debajo: conclusión con precaución

# Indicadores: nombre visible, unidad, sentido ("alto" = un valor alto es malo) y umbral por defecto
KPIS = {
    "rotacion":      dict(nombre="Tasa de rotación", unidad="%", malo="alto", umbral=25.0, area="Rotación y retención"),
    "abandono_1a":   dict(nombre="Abandono en el primer año", unidad="%", malo="alto", umbral=30.0, area="Rotación y retención"),
    "fuga_talento":  dict(nombre="Fuga de talento clave", unidad="%", malo="alto", umbral=25.0, area="Rotación y retención"),
    "absentismo":    dict(nombre="Tasa de absentismo", unidad="%", malo="alto", umbral=4.0, area="Absentismo y carga"),
    "bradford_alto": dict(nombre="Personas con ausencias cortas repetidas (Bradford ≥ 250)", unidad="%", malo="alto", umbral=15.0, area="Absentismo y carga"),
    "horas_extra":   dict(nombre="Horas extra medias", unidad="h/mes", malo="alto", umbral=10.0, area="Absentismo y carga"),
    "engagement":    dict(nombre="Engagement medio", unidad="/10", malo="bajo", umbral=6.0, area="Engagement"),
    "enps":          dict(nombre="eNPS", unidad="", malo="bajo", umbral=0.0, area="Engagement"),
    "formacion":     dict(nombre="Formación por empleado", unidad="h/año", malo="bajo", umbral=10.0, area="Talento y desarrollo"),
    "brecha":        dict(nombre="Brecha salarial de género (máx. por nivel)", unidad="%", malo="alto", umbral=5.0, area="Diversidad y equidad"),
}
# Qué denominador manda para la regla de muestra mínima en cada indicador
DENOMINADOR = {"abandono_1a": "n_nuevos", "fuga_talento": "n_talento"}
# Peso de negocio de cada indicador para priorizar (coste para la empresa)
PESO = {"rotacion": 1.2, "abandono_1a": 1.1, "fuga_talento": 1.4, "absentismo": 1.1, "bradford_alto": 0.8,
        "horas_extra": 0.9, "engagement": 1.0, "enps": 0.9, "formacion": 0.7, "brecha": 1.0}

# Dimensiones por las que se buscan focos (variables que se cruzan)
DIMENSIONES = ["Departamento", "Turno", "Sede", "Nivel", "Tipo_Contrato", "Modalidad", "Responsable"]
CRUCES = [("Departamento", "Turno"), ("Departamento", "Sede"), ("Departamento", "Nivel")]


ETIQUETA = {"Genero": "Género", "Tipo_Contrato": "Tipo de contrato", "Promocion_2_Anios": "Promoción"}


def et(d):
    return ETIQUETA.get(d, d.replace("_", " "))


def fmt(x, dec=1, unidad=""):
    """Número en formato español: 5.5 -> '5,5'."""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "s/d"
    s = f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s} {unidad}".strip()


# ---------------------------------------------------------------------------
# 1. CARGA
# ---------------------------------------------------------------------------
def cargar(archivo, nombre="datos.csv"):
    """Lee un CSV o un Excel. En Excel usa la hoja 'Empleados' si existe (si no, la primera)."""
    if str(nombre).lower().endswith((".xlsx", ".xls")):
        hojas = pd.read_excel(archivo, sheet_name=None, dtype=object)
        return hojas.get("Empleados", next(iter(hojas.values())))
    return pd.read_csv(archivo, dtype=object, sep=None, engine="python", encoding="utf-8-sig")


# ---------------------------------------------------------------------------
# 2. CALIDAD DEL DATO
# ---------------------------------------------------------------------------
def _clave(s):
    """'  Atención al cliente ' -> 'atencion al cliente' (para comparar textos)."""
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s).strip().lower()


def _a_numero(v):
    """Convierte '31.500 €', '7,5', ' 12 ' en número. Devuelve (número, ¿había que corregir formato?)."""
    if v is None or (isinstance(v, float) and np.isnan(v)) or (isinstance(v, str) and v.strip() == ""):
        return np.nan, False
    if isinstance(v, (int, float, np.integer, np.floating)):
        return float(v), False
    s = str(v).strip()
    try:
        return float(s), False
    except ValueError:
        pass
    s = re.sub(r"[€%\s]", "", s)
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        return float(s), True
    except ValueError:
        return np.nan, True


def _a_fecha(v):
    """Acepta AAAA-MM-DD, DD/MM/AAAA o fechas de Excel. Devuelve (fecha, ¿había que corregir formato?)."""
    if v is None or (isinstance(v, float) and np.isnan(v)) or (isinstance(v, str) and v.strip() == ""):
        return pd.NaT, False
    if isinstance(v, (pd.Timestamp,)) or hasattr(v, "year"):
        return pd.Timestamp(v), False
    s = str(v).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}( 00:00:00)?", s):
        return pd.Timestamp(s[:10]), False
    f = pd.to_datetime(s, dayfirst=True, errors="coerce")
    return f, True


def limpiar(df_original):
    """Detecta y corrige problemas de calidad. Devuelve (datos limpios, informe, puntuación de calidad)."""
    df = df_original.copy()
    faltan = [c for c in COLUMNAS if c not in df.columns]
    if faltan:
        raise ValueError("Faltan columnas obligatorias: " + ", ".join(faltan))
    df = df[COLUMNAS].copy()
    df["ID_Empleado"] = df["ID_Empleado"].astype(str).str.strip()
    n_inicial = len(df)
    informe = []
    con_problema = pd.Series(False, index=df.index)   # filas con alguna incidencia

    def anotar(problema, n, accion, ejemplos="", filas=None):
        if n:
            informe.append(dict(Problema=problema, Registros=int(n), Acción=accion, Ejemplos=ejemplos))
            if filas is not None:
                con_problema.loc[filas] = True

    # 2.1 Formatos de texto (mayúsculas, espacios, tildes) -> se unifica con la forma más frecuente
    cambios, ej = pd.Series(False, index=df.index), []
    for c in TEXTO:
        col = df[c].where(df[c].notna(), None)
        txt = col.dropna().astype(str)
        claves = txt.map(_clave)
        canon = (pd.DataFrame({"t": txt.str.strip(), "k": claves}).groupby("k")["t"]
                 .agg(lambda x: x.value_counts().index[0]))
        nuevo = txt.map(lambda t: canon[_clave(t)])
        dif = nuevo != txt
        if dif.any():
            ej += [f"'{a}' → '{b}'" for a, b in zip(txt[dif].head(2), nuevo[dif].head(2))]
            cambios.loc[dif[dif].index] = True
        df.loc[txt.index, c] = nuevo
    anotar("Formato de texto incoherente", cambios.sum(), "Se unifica con la forma más frecuente",
           "; ".join(ej[:4]), cambios[cambios].index)

    # 2.2 Formatos numéricos y de fecha
    mal_num, ej = pd.Series(False, index=df.index), []
    for c in NUMEROS:
        res = df[c].map(_a_numero)
        corr = res.map(lambda r: r[1])
        if corr.any():
            ej += [f"{c}: '{v}'" for v in df.loc[corr, c].head(2)]
        mal_num |= corr
        df[c] = res.map(lambda r: r[0]).astype(float)
    mal_fecha = pd.Series(False, index=df.index)
    for c in FECHAS:
        res = df[c].map(_a_fecha)
        corr = res.map(lambda r: r[1])
        if corr.any():
            ej += [f"{c}: '{v}'" for v in df.loc[corr, c].head(2)]
        mal_fecha |= corr
        df[c] = pd.to_datetime(res.map(lambda r: r[0]))
    anotar("Formato numérico o de fecha incorrecto", (mal_num | mal_fecha).sum(),
           "Se convierte al formato correcto (número / AAAA-MM-DD)", "; ".join(ej[:4]), (mal_num | mal_fecha)[lambda s: s].index)

    # 2.3 Duplicados exactos
    dup = df.duplicated(keep="first")
    anotar("Filas duplicadas", dup.sum(), "Se elimina la copia",
           ", ".join(df.loc[dup, "ID_Empleado"].head(5)))
    df = df[~dup]
    con_problema = con_problema[df.index]

    # 2.4 Mismo ID con datos distintos
    rep = df["ID_Empleado"].duplicated(keep=False)
    ids = sorted(df.loc[rep, "ID_Empleado"].unique())
    anotar("Mismo ID con datos distintos", len(ids),
           "No se sabe qué registro es el correcto: se excluyen ambos y se pide revisión", ", ".join(ids[:5]))
    df = df[~rep]
    con_problema = con_problema[df.index]

    # 2.5 Valores fuera de rango -> se convierten en desconocidos
    fuera, ej = pd.Series(False, index=df.index), []
    for c, (lo, hi) in RANGOS.items():
        m = df[c].notna() & ~df[c].between(lo, hi)
        if m.any():
            ej += [f"{c}={fmt(v, 0)} ({i})" for v, i in zip(df.loc[m, c].head(2), df.loc[m, "ID_Empleado"].head(2))]
            df.loc[m, c] = np.nan
            fuera |= m
    anotar("Valor fuera de rango", fuera.sum(), "Se trata como dato desconocido (no se inventa)", "; ".join(ej[:4]), fuera[fuera].index)

    # 2.6 Incoherencias en altas y bajas -> fiable_rotacion = False
    inc1 = df["Fecha_Baja"].notna() & (df["Fecha_Baja"] < df["Fecha_Alta"])
    inc2 = (df["Estado"] == "Activo") & df["Fecha_Baja"].notna()
    inc3 = (df["Estado"] == "Baja") & df["Fecha_Baja"].isna()
    inc = inc1 | inc2 | inc3
    df["fiable_rotacion"] = ~inc
    ej = ([f"{i}: baja anterior al alta" for i in df.loc[inc1, "ID_Empleado"].head(2)] +
          [f"{i}: activo con fecha de baja" for i in df.loc[inc2, "ID_Empleado"].head(2)] +
          [f"{i}: baja sin fecha" for i in df.loc[inc3, "ID_Empleado"].head(1)])
    anotar("Incoherencia en altas/bajas", inc.sum(), "Se excluye del cálculo de rotación y se marca para revisión",
           "; ".join(ej), inc[inc].index)

    # 2.7 Valores ausentes (informativo: se excluyen solo del indicador afectado)
    vacios = df[["Departamento", "Salario_Anual", "Engagement", "Recomendaria_0_10", "Desempeno",
                 "Dias_Absentismo", "Horas_Formacion"]].isna()
    nulos = vacios.any(axis=1) & ~fuera
    det = ", ".join(f"{c} ({n})" for c, n in vacios.sum().items() if n)
    anotar("Valores vacíos", nulos.sum(), "No se rellenan: se excluyen solo del indicador afectado", det, nulos[nulos].index)

    df["Departamento"] = df["Departamento"].fillna("Sin informar")
    calidad = 100 * (1 - (con_problema.sum() + (n_inicial - len(df))) / n_inicial)
    resumen = dict(n_inicial=n_inicial, n_final=len(df), calidad=calidad)
    return df.reset_index(drop=True), pd.DataFrame(informe), resumen


# ---------------------------------------------------------------------------
# 3. INDICADORES
# ---------------------------------------------------------------------------
def periodo(corte):
    corte = pd.Timestamp(corte)
    return corte - pd.DateOffset(years=1) + pd.Timedelta(days=1), corte


def indicadores(g, corte, con_brecha=True):
    """Calcula los 10 indicadores para un grupo de empleados g."""
    ini, fin = periodo(corte)
    f = g[g["fiable_rotacion"]]
    baja_per = f["Fecha_Baja"].between(ini, fin)
    plant_ini = ((f["Fecha_Alta"] < ini) & (f["Fecha_Baja"].isna() | (f["Fecha_Baja"] >= ini))).sum()
    plant_fin = ((f["Fecha_Alta"] <= fin) & (f["Fecha_Baja"].isna() | (f["Fecha_Baja"] > fin))).sum()
    media = (plant_ini + plant_fin) / 2
    nuevos = f["Fecha_Alta"].between(ini, fin)
    talento = f["Desempeno"] >= 8
    brad = g["Episodios_Ausencia"] ** 2 * g["Dias_Absentismo"]
    r = g["Recomendaria_0_10"].dropna()
    ab = g["Dias_Absentismo"].dropna()
    k = dict(
        n=len(g), n_nuevos=int(nuevos.sum()), n_talento=int(talento.sum()), bajas=int(baja_per.sum()),
        rotacion=100 * baja_per.sum() / media if media else np.nan,
        abandono_1a=100 * baja_per[nuevos].mean() if nuevos.any() else np.nan,
        fuga_talento=100 * baja_per[talento].mean() if talento.any() else np.nan,
        absentismo=100 * ab.sum() / (len(ab) * DIAS_LABORABLES) if len(ab) else np.nan,
        bradford_alto=100 * (brad.dropna() >= 250).mean() if brad.notna().any() else np.nan,
        horas_extra=g["Horas_Extra_Mes"].mean(),
        engagement=g["Engagement"].mean(),
        eng_bajo=100 * (g["Engagement"].dropna() < 5).mean() if g["Engagement"].notna().any() else np.nan,
        enps=100 * ((r >= 9).mean() - (r <= 6).mean()) if len(r) else np.nan,
        formacion=g["Horas_Formacion"].mean(),
        brecha=np.nan,
    )
    if con_brecha:
        b = brecha_por_nivel(g)
        if len(b):
            k["brecha"] = b["Brecha (%)"].abs().max()
    return k


def brecha_por_nivel(g, minimo=5):
    filas = []
    for nivel, s in g.groupby("Nivel"):
        h = s.loc[s["Genero"] == "Hombre", "Salario_Anual"].dropna()
        m = s.loc[s["Genero"] == "Mujer", "Salario_Anual"].dropna()
        if len(h) >= minimo and len(m) >= minimo:
            filas.append({"Nivel": nivel, "Hombres": len(h), "Mujeres": len(m), "Salario medio H": h.mean(),
                          "Salario medio M": m.mean(), "Brecha (%)": 100 * (h.mean() - m.mean()) / h.mean()})
    return pd.DataFrame(filas)


def estado_kpi(clave, valor, umbrales):
    """'alerta' si el valor cruza el umbral, 'ok' si no."""
    if valor is None or np.isnan(valor):
        return "s/d"
    u = umbrales[clave]
    return "alerta" if (valor > u if KPIS[clave]["malo"] == "alto" else valor < u) else "ok"


# ---------------------------------------------------------------------------
# 4. BÚSQUEDA DE FOCOS (cruce de variables)
# ---------------------------------------------------------------------------
def _segmentos(df):
    """Todos los grupos posibles: por cada dimensión y por cruces de dos dimensiones."""
    segs = []
    for d in DIMENSIONES:
        if df[d].nunique() < 2:
            continue
        for v, g in df.groupby(d):
            if v == "Sin informar":
                continue
            segs.append(dict(etiqueta=f"{et(d)}: {v}", dims=((d, v),), ids=frozenset(g.index), nivel1=True))
    for a, b in CRUCES:
        if df[a].nunique() < 2 or df[b].nunique() < 2:
            continue
        for (va, vb), g in df.groupby([a, b]):
            segs.append(dict(etiqueta=f"{et(a)}: {va} · {et(b)}: {vb}", dims=((a, va), (b, vb)),
                             ids=frozenset(g.index), nivel1=False))
    # quitar grupos idénticos (p. ej. 'IT' y 'Responsable R11' si son las mismas personas)
    por_ids = {}
    prio = {d: i for i, d in enumerate(DIMENSIONES)}
    for s in segs:
        if len(s["ids"]) == len(df):
            continue
        k = s["ids"]
        if k not in por_ids:
            por_ids[k] = s
            continue
        o = por_ids[k]
        if len(o["dims"]) == 1 and len(s["dims"]) == 1:
            if prio[s["dims"][0][0]] < prio[o["dims"][0][0]]:
                por_ids[k] = s          # 'Departamento: IT' es mejor etiqueta que 'Responsable: R11'
        elif len(o["dims"]) == 1 and len(s["dims"]) == 2:
            if o["dims"][0] != s["dims"][0]:
                por_ids[k] = dict(s, nivel1=True)   # 'Operaciones · Turno Noche' es mejor que 'Turno: Noche'
    return list(por_ids.values())


def _desviacion(clave, valor, ref):
    """Cuánto peor es el grupo que la empresa (0 = igual)."""
    if np.isnan(valor) or np.isnan(ref):
        return 0.0
    if clave == "enps":
        return (ref - valor) / 100
    if clave == "engagement":
        return (ref - valor) / max(ref, 1)
    if KPIS[clave]["malo"] == "alto":
        return (valor - ref) / max(abs(ref), 1e-9)
    return (ref - valor) / max(abs(ref), 1e-9)


def _dispara(clave, valor, ref, umbrales):
    """Regla de alerta de un grupo: umbral fijo o desviación relevante respecto a la empresa."""
    if valor is None or np.isnan(valor):
        return False
    if estado_kpi(clave, valor, umbrales) == "alerta":
        return _desviacion(clave, valor, ref) > 0.05   # además, peor que la media de la empresa
    if clave == "engagement":
        return ref - valor >= 1.0
    if clave == "enps":
        return ref - valor >= 30
    if KPIS[clave]["malo"] == "alto":
        minimo = 10 if KPIS[clave]["unidad"] == "%" else 0   # en porcentajes, al menos 10 puntos de diferencia
        return valor >= 1.5 * ref and valor - ref > minimo
    return valor <= 0.6 * ref


def buscar_focos(df, corte, umbrales):
    """Para cada indicador, encuentra los grupos donde se concentra el problema."""
    emp = indicadores(df, corte)
    segs = _segmentos(df)
    for s in segs:
        s["k"] = indicadores(df.loc[list(s["ids"])], corte, con_brecha=False)
    focos, no_concluyentes = [], []
    for clave in KPIS:
        if clave == "brecha":
            continue
        ref = emp[clave]
        cand = []
        for s in segs:
            n_rel = s["k"][DENOMINADOR.get(clave, "n")]
            if not _dispara(clave, s["k"][clave], ref, umbrales):
                continue
            if n_rel < MUESTRA_MIN:
                if n_rel >= 5 and _desviacion(clave, s["k"][clave], ref) >= 1.0:
                    no_concluyentes.append(dict(seg=s, clave=clave, n=n_rel))
                continue
            if not s["nivel1"]:
                continue
            score = _desviacion(clave, s["k"][clave], ref) * np.sqrt(n_rel)
            cand.append(dict(seg=s, clave=clave, n=n_rel, score=score))
        cand.sort(key=lambda c: -c["score"])
        elegidos = []
        for c in cand:
            ids = c["seg"]["ids"]
            reemplazar, descartar = None, False
            for e in elegidos:
                eids = e["seg"]["ids"]
                inter = len(ids & eids) / min(len(ids), len(eids))
                if inter < 0.7:
                    continue
                # ¿uno está contenido en el otro? -> ¿el problema vive solo en el subgrupo?
                if ids < eids or eids < ids:
                    hijo, padre = (c, e) if ids < eids else (e, c)
                    resto = df.loc[list(padre["seg"]["ids"] - hijo["seg"]["ids"])]
                    k_resto = indicadores(resto, corte, con_brecha=False)
                    resto_malo = (k_resto[DENOMINADOR.get(clave, "n")] >= MUESTRA_MIN and
                                  _dispara(clave, k_resto[clave], ref, umbrales))
                    ganador = padre if resto_malo else hijo
                    if ganador is c:
                        reemplazar = e
                    else:
                        descartar = True
                else:
                    descartar = True
                break
            if descartar:
                continue
            if reemplazar is not None:
                elegidos[elegidos.index(reemplazar)] = c
            else:
                elegidos.append(c)
            if len(elegidos) >= 3:
                break
        focos += elegidos
    return emp, focos, _filtrar_no_concluyentes(no_concluyentes, focos)


def _filtrar_no_concluyentes(nc, focos):
    """Grupos pequeños que dispararían una alerta pero no permiten concluir (se informan aparte)."""
    vistos, salida = set(), []
    for x in sorted(nc, key=lambda x: x["n"]):
        if any(x["seg"]["ids"] <= f["seg"]["ids"] and f["clave"] == x["clave"] for f in focos):
            continue   # ya está explicado por un foco mayor del mismo indicador
        if x["seg"]["ids"] in vistos or any(x["seg"]["ids"] & v for v in vistos):
            continue   # un aviso por grupo
        vistos.add(x["seg"]["ids"])
        salida.append(x)
    return salida[:4]


# ---------------------------------------------------------------------------
# 5. DIAGNÓSTICO: hipótesis, límites y recomendaciones
# ---------------------------------------------------------------------------
def _perfil(g, resto, corte):
    """Compara un grupo con el resto de la empresa en variables que pueden ayudar a explicar el problema."""
    ini, fin = periodo(corte)
    p = {}
    p["horas_extra"] = (g["Horas_Extra_Mes"].mean(), resto["Horas_Extra_Mes"].mean())
    p["engagement"] = (g["Engagement"].mean(), resto["Engagement"].mean())
    p["formacion"] = (g["Horas_Formacion"].mean(), resto["Horas_Formacion"].mean())
    p["temporal"] = (100 * (g["Tipo_Contrato"] == "Temporal").mean(), 100 * (resto["Tipo_Contrato"] == "Temporal").mean())
    p["promocion"] = (100 * (g["Promocion_2_Anios"] == "Sí").mean(), 100 * (resto["Promocion_2_Anios"] == "Sí").mean())
    p["desempeno"] = (g["Desempeno"].mean(), resto["Desempeno"].mean())
    # salario: se compara con personas del mismo nivel para no confundir con la composición del grupo
    rel = []
    for nivel, s in g.groupby("Nivel"):
        ref = resto.loc[resto["Nivel"] == nivel, "Salario_Anual"].median()
        if not np.isnan(ref):
            rel += list(s["Salario_Anual"].dropna() / ref)
    p["salario_rel"] = (100 * (np.median(rel) - 1) if rel else np.nan, 0.0)
    ant = (pd.Timestamp(corte) - g["Fecha_Alta"]).dt.days / 30.4
    p["antig_corta"] = (100 * (ant < 12).mean(), 100 * (((pd.Timestamp(corte) - resto["Fecha_Alta"]).dt.days / 30.4) < 12).mean())
    salidas = g.loc[g["Fecha_Baja"].between(ini, fin) & g["fiable_rotacion"], "Motivo_Salida"].dropna()
    p["motivos"] = salidas.value_counts()
    # concentración del absentismo: ¿cuánto del total lo explica la persona con más días?
    d = g["Dias_Absentismo"].dropna()
    p["conc_abs"] = 100 * d.max() / d.sum() if d.sum() > 0 else 0
    p["episodios_med"] = (g["Episodios_Ausencia"].median(), resto["Episodios_Ausencia"].median())
    return p


# Biblioteca de reglas: (señal observada en el grupo) -> hipótesis, cómo comprobarla y acción.
def _hipotesis(claves, p, seg):
    H = []
    he, eng, form, temp, prom, des, sal, nuevos = (p["horas_extra"], p["engagement"], p["formacion"], p["temporal"],
                                                    p["promocion"], p["desempeno"], p["salario_rel"], p["antig_corta"])
    motivos = p["motivos"]
    motivo_top = motivos.index[0] if len(motivos) else None
    peso_top = motivos.iloc[0] / motivos.sum() if len(motivos) else 0
    es_resp = any(d == "Responsable" for d, _ in seg["dims"])
    problemas_ausencia = {"absentismo", "bradford_alto"} & claves
    problemas_salida = {"rotacion", "abandono_1a", "fuga_talento"} & claves

    if (problemas_ausencia or "engagement" in claves) and he[0] >= 1.4 * he[1] and he[0] - he[1] > 2:
        H.append(dict(
            texto="**Sobrecarga de trabajo o fatiga.** El grupo hace "
                  f"{fmt(he[0])} h extra/mes frente a {fmt(he[1])} h en el resto de la empresa.",
            comprobar="Revisar cuadrantes y horas extra por persona; entrevistas sobre carga y descanso.",
            accion="Redistribuir la carga y limitar las horas extra; valorar reforzar la plantilla del grupo.",
            area="Organización del trabajo"))
    if (problemas_ausencia or problemas_salida) and not np.isnan(eng[0]) and eng[1] - eng[0] >= 0.8:
        H.append(dict(
            texto=f"**Desmotivación o mal clima.** El engagement es {fmt(eng[0])} frente a {fmt(eng[1])} en el resto.",
            comprobar="Grupo de discusión (focus group) o encuesta breve de clima para saber qué lo explica.",
            accion="Plan de clima con el mando del grupo (reconocimiento, comunicación, escucha).",
            area="Clima y engagement"))
    if problemas_ausencia and p["episodios_med"][0] > p["episodios_med"][1] + 1:
        H.append(dict(
            texto="**Ausencias cortas y repetidas** (más episodios de lo habitual), patrón que suele asociarse "
                  "a desgaste o desmotivación más que a enfermedad prolongada.",
            comprobar="Entrevistas de retorno tras cada ausencia; analizar en qué días se concentran.",
            accion="Protocolo de entrevistas de retorno y seguimiento del bienestar.",
            area="Absentismo"))
    if problemas_salida and not np.isnan(form[0]) and form[0] <= 0.75 * form[1]:
        H.append(dict(
            texto=f"**Acogida y formación insuficientes.** {fmt(form[0], 0)} h de formación frente a {fmt(form[1], 0)} h en el resto.",
            comprobar="Entrevistar a las últimas incorporaciones y a quienes se fueron en sus primeros meses.",
            accion="Diseñar un plan de acogida (onboarding) con formación inicial y una persona de referencia (mentor).",
            area="Talento y formación"))
    if problemas_salida and temp[0] >= temp[1] + 15:
        H.append(dict(
            texto=f"**Precariedad contractual.** {fmt(temp[0], 0)} % de contratos temporales frente a {fmt(temp[1], 0)} % en el resto.",
            comprobar="Comparar la rotación de temporales e indefinidos dentro del grupo.",
            accion="Revisar la política de contratación y ofrecer un itinerario claro de paso a indefinido.",
            area="Contratación"))
    if problemas_salida and not np.isnan(sal[0]) and sal[0] <= -5:
        H.append(dict(
            texto=f"**Salario poco competitivo.** La mediana salarial está un {fmt(-sal[0], 0)} % por debajo "
                  "de la de personas del mismo nivel en otros grupos.",
            comprobar="Comparar con salarios de mercado (estudios retributivos) para este tipo de puesto.",
            accion="Revisión salarial o paquete de retribución flexible para los puestos afectados.",
            area="Compensación"))
    if "fuga_talento" in claves or ("rotacion" in claves and des[0] >= des[1] + 0.5):
        if prom[0] <= prom[1]:
            H.append(dict(
                texto=f"**Falta de desarrollo profesional.** Solo un {fmt(prom[0], 0)} % ha sido promocionado en 2 años "
                      f"(resto: {fmt(prom[1], 0)} %), pese a un desempeño de {fmt(des[0])}.",
                comprobar="Entrevistas de permanencia (stay interviews) con las personas de alto desempeño.",
                accion="Definir planes de carrera y promoción interna para el talento clave; revisar a quién se promociona.",
                area="Desarrollo"))
    if es_resp and ({"engagement", "enps"} & claves or problemas_salida):
        H.append(dict(
            texto="**Posible influencia del estilo de liderazgo.** El problema se concentra en el equipo de un mismo "
                  "responsable. Esto es una señal para investigar, **no una prueba** contra esa persona.",
            comprobar="Evaluación 360º del responsable y entrevistas confidenciales con el equipo.",
            accion="Acompañamiento al mando (coaching o formación en liderazgo) si se confirma.",
            area="Liderazgo"))
    if motivo_top and len(motivos) and motivos.sum() >= 3 and peso_top >= 0.4:
        H.append(dict(
            texto=f"**Motivo de salida dominante:** «{motivo_top}» ({motivos.iloc[0]} de {motivos.sum()} salidas). "
                  "Es lo que declararon las personas al irse; puede no ser el único motivo.",
            comprobar="Contrastar con entrevistas de salida en profundidad.",
            accion="Usar ese motivo como punto de partida del plan de retención del grupo.",
            area="Retención", evidencia=True))
    return H


def _dentro_del_grupo(g, claves, seg, corte):
    """Dentro de un foco, ¿hay un subgrupo (sede, nivel, turno...) donde el problema sea aún mayor?"""
    usadas = {d for d, _ in seg["dims"]}
    lineas = []
    for c in claves:
        total = indicadores(g, corte, con_brecha=False)[c]
        mejor = None
        for d in [x for x in DIMENSIONES + ["Genero"] if x not in usadas and x != "Responsable"]:
            if g[d].nunique() < 2:
                continue
            for v, sub in g.groupby(d):
                k = indicadores(sub, corte, con_brecha=False)
                if k[DENOMINADOR.get(c, "n")] < MUESTRA_MIN or np.isnan(k[c]):
                    continue
                dev = _desviacion(c, k[c], total)
                if dev >= 0.25 and (mejor is None or dev > mejor[0]):
                    mejor = (dev, d, v, k[c], k[DENOMINADOR.get(c, "n")])
        if mejor:
            u = KPIS[c]["unidad"]
            lineas.append(f"Dentro del grupo, {KPIS[c]['nombre'].lower()} es mayor en **{et(mejor[1])}: "
                          f"{mejor[2]}** ({fmt(mejor[3], 1, u)}, {mejor[4]} personas).")
    return lineas


def diagnosticar(df, corte, umbrales):
    """Junta todo: focos -> hallazgos con evidencia, hipótesis, límites y acciones priorizadas."""
    emp, focos, nc = buscar_focos(df, corte, umbrales)
    # agrupar los focos por grupo de personas (un mismo grupo puede tener varios problemas)
    grupos = {}
    for f in focos:
        k = f["seg"]["ids"]
        grupos.setdefault(k, dict(seg=f["seg"], claves=[], score=0.0))
        grupos[k]["claves"].append(f["clave"])
        grupos[k]["score"] += f["score"] * PESO[f["clave"]]
    # Regla anti doble conteo: si un grupo deja de tener el problema al quitar a las personas
    # de un hallazgo más importante, ese grupo no es un foco propio (p. ej. 'Sede Valencia' por el turno de noche).
    orden = sorted(grupos.values(), key=lambda gr: -gr["score"])
    for i, gr in enumerate(orden):
        sigue = []
        for c in gr["claves"]:
            explicado = False
            for mayor in orden[:i]:
                if mayor.get("descartado") or not (gr["seg"]["ids"] & mayor["seg"]["ids"]):
                    continue
                resto = df.loc[list(gr["seg"]["ids"] - mayor["seg"]["ids"])]
                kr = indicadores(resto, corte, con_brecha=False)
                if kr[DENOMINADOR.get(c, "n")] < MUESTRA_MIN or not _dispara(c, kr[c], emp[c], umbrales):
                    explicado = True
                    gr.setdefault("explicado_por", set()).add(mayor["seg"]["etiqueta"])
                    break
            if not explicado:
                sigue.append(c)
        if not sigue:
            gr["descartado"] = True
        gr["claves"] = sigue
    grupos = {k: gr for k, gr in grupos.items() if not gr.get("descartado")}

    hallazgos = []
    for k, gr in grupos.items():
        seg = gr["seg"]
        g = df.loc[list(k)]
        resto = df.drop(index=list(k))
        p = _perfil(g, resto, corte)
        n = len(g)
        datos = []
        for c in gr["claves"]:
            u = KPIS[c]["unidad"]
            datos.append(f"{KPIS[c]['nombre']}: **{fmt(seg['k'][c], 1, u)}** frente a {fmt(emp[c], 1, u)} en el total de la empresa")
        datos += _dentro_del_grupo(g, gr["claves"], seg, corte)
        hip = _hipotesis(set(gr["claves"]), p, seg)
        limites = []
        if n < MUESTRA_PRUDENTE:
            limites.append(f"Grupo de {n} personas: el resultado debe tomarse con precaución.")
        if {"absentismo"} & set(gr["claves"]) and p["conc_abs"] >= 35:
            limites.append(f"Una sola persona explica el {fmt(p['conc_abs'], 0)} % de los días de ausencia: puede ser una "
                           "baja larga y no un problema del grupo.")
        if not hip:
            limites.append("Los datos disponibles **no permiten identificar factores asociados**. Hace falta "
                           "información cualitativa (entrevistas, encuesta) antes de actuar.")
        limites.append("Las hipótesis se basan en coincidencias en los datos (correlación), no demuestran la causa.")
        afectados = n
        score = gr["score"]
        prioridad = "Alta" if score >= 7 else ("Media" if score >= 3 else "Baja")
        etiqueta = seg["etiqueta"]
        dep = g["Departamento"].value_counts(normalize=True)
        if (df["Departamento"].nunique() > 1 and not any(d == "Departamento" for d, _ in seg["dims"])
                and len(dep) and dep.iloc[0] >= 0.9):
            etiqueta += f" ({fmt(100 * dep.iloc[0], 0)} % en {dep.index[0]})"
        hallazgos.append(dict(grupo=etiqueta, n=n, claves=gr["claves"], datos=datos, hipotesis=hip,
                              limites=limites, score=score, prioridad=prioridad, afectados=afectados))
    hallazgos.sort(key=lambda h: -h["score"])

    # señales no concluyentes (muestra pequeña)
    avisos = []
    for x in nc:
        g = df.loc[list(x["seg"]["ids"])]
        c = x["clave"]
        extra = ""
        if c == "absentismo":
            d = g["Dias_Absentismo"].dropna()
            if d.sum() and d.max() / d.sum() >= 0.35:
                extra = f" Además, una sola persona acumula el {fmt(100 * d.max() / d.sum(), 0)} % de los días (posible baja larga)."
        avisos.append(f"**{x['seg']['etiqueta']}** muestra {KPIS[c]['nombre'].lower()} de "
                      f"{fmt(x['seg']['k'][c], 1, KPIS[c]['unidad'])}, pero solo con {x['n']} personas: "
                      f"**no se puede concluir nada**.{extra}")

    # brecha salarial (nivel empresa)
    br = brecha_por_nivel(df)
    brecha_txt = None
    if len(br):
        peor = br.loc[br["Brecha (%)"].abs().idxmax()]
        signos = set(np.sign(br["Brecha (%)"].round(1)))
        if abs(peor["Brecha (%)"]) <= umbrales["brecha"]:
            brecha_txt = dict(alerta=False,
                dato=f"Ningún nivel supera el umbral del {fmt(umbrales['brecha'], 0)} % (máxima diferencia: "
                     f"{fmt(abs(peor['Brecha (%)']), 1)} % en el nivel {peor['Nivel']}).",
                lectura="Los datos **no muestran evidencia** de una brecha salarial de género relevante.",
                limite="Es una brecha bruta por nivel; un análisis completo exigiría comparar puestos de igual valor.",
                accion=None)
        else:
            quien = "los hombres" if peor["Brecha (%)"] > 0 else "las mujeres"
            consistente = len(signos - {0}) == 1
            brecha_txt = dict(alerta=True,
                dato=f"En el nivel **{peor['Nivel']}**, {quien} cobran de media un {fmt(abs(peor['Brecha (%)']), 1)} % más.",
                lectura=("La diferencia va en el **mismo sentido en todos los niveles**: merece un análisis detallado."
                         if consistente else
                         "En otros niveles la diferencia va en **sentido contrario**: no hay un patrón consistente."),
                limite="Es una brecha bruta: no tiene en cuenta el puesto concreto, el departamento ni la antigüedad. "
                       "**No permite concluir que exista discriminación.**",
                accion="Hacer una auditoría retributiva por puestos de igual valor (referencia: Directiva UE 2023/970).")

    # plan de acción priorizado
    plan = []
    for h in hallazgos:
        for x in [x for x in h["hipotesis"] if not x.get("evidencia")]:
            plan.append({"Prioridad": h["prioridad"], "Grupo": h["grupo"], "Personas": h["n"],
                         "Problema": ", ".join(KPIS[c]["nombre"] for c in h["claves"]),
                         "Primero comprobar": x["comprobar"], "Acción propuesta": x["accion"], "_s": h["score"]})
        if not [x for x in h["hipotesis"] if not x.get("evidencia")]:
            plan.append({"Prioridad": h["prioridad"], "Grupo": h["grupo"], "Personas": h["n"],
                         "Problema": ", ".join(KPIS[c]["nombre"] for c in h["claves"]),
                         "Primero comprobar": "Entrevistas o encuesta para entender las causas",
                         "Acción propuesta": "Decidir la actuación cuando se conozcan las causas", "_s": h["score"]})
    if brecha_txt and brecha_txt["alerta"]:
        plan.append({"Prioridad": "Media", "Grupo": "Toda la empresa", "Personas": len(df),
                     "Problema": "Brecha salarial de género", "Primero comprobar": "Auditoría retributiva por puestos",
                     "Acción propuesta": "Corregir las diferencias que no estén justificadas", "_s": 1.5})
    plan = pd.DataFrame(plan)
    if len(plan):
        orden = {"Alta": 0, "Media": 1, "Baja": 2}
        plan = (plan.assign(_o=plan["Prioridad"].map(orden)).sort_values(["_o", "_s"], ascending=[True, False])
                .drop(columns=["_o", "_s"]).reset_index(drop=True))
        plan.index += 1
    return dict(empresa=emp, hallazgos=hallazgos, avisos=avisos, brecha=brecha_txt, plan=plan)


# ---------------------------------------------------------------------------
# 6. INFORME DESCARGABLE (texto Markdown)
# ---------------------------------------------------------------------------
def informe_markdown(dx, resumen_calidad, umbrales, empresa="la empresa"):
    e = dx["empresa"]
    L = [f"# Diagnos · Informe de diagnóstico de {empresa}", "",
         f"Registros analizados: {resumen_calidad['n_final']} de {resumen_calidad['n_inicial']} · "
         f"Calidad del dato: {fmt(resumen_calidad['calidad'], 0)} %", "", "## Indicadores de la empresa", "",
         "| Indicador | Valor | Umbral | Estado |", "|---|---|---|---|"]
    for c, m in KPIS.items():
        est = estado_kpi(c, e[c], umbrales)
        L.append(f"| {m['nombre']} | {fmt(e[c], 1, m['unidad'])} | {fmt(umbrales[c], 1, m['unidad'])} | "
                 f"{'⚠️ Alerta' if est == 'alerta' else ('OK' if est == 'ok' else 's/d')} |")
    L += ["", "## Hallazgos", ""]
    for i, h in enumerate(dx["hallazgos"], 1):
        L += [f"### {i}. {h['grupo']} ({h['n']} personas) · Prioridad {h['prioridad']}", "",
              "**🟢 Lo que muestran los datos**"] + [f"- {d}" for d in h["datos"]]
        L += ["", "**🟡 Hipótesis a comprobar (no demostradas)**"]
        L += [f"- {x['texto']} *Cómo comprobarlo:* {x['comprobar']}" for x in h["hipotesis"]] or ["- Ninguna"]
        L += ["", "**🔴 Límites**"] + [f"- {x}" for x in h["limites"]] + [""]
    if dx["brecha"]:
        b = dx["brecha"]
        L += ["## Equidad salarial", "", f"- {b['dato']}", f"- {b['lectura']}", f"- {b['limite']}", ""]
    if dx["avisos"]:
        L += ["## Señales no concluyentes", ""] + [f"- {a}" for a in dx["avisos"]] + [""]
    if len(dx["plan"]):
        cols = list(dx["plan"].columns)
        L += ["## Plan de acción priorizado", "", "| # | " + " | ".join(cols) + " |",
              "|---" * (len(cols) + 1) + "|"]
        L += [f"| {i} | " + " | ".join(str(v) for v in fila) + " |" for i, fila in dx["plan"].iterrows()]
    L += ["", "---", "*Diagnos identifica patrones y propone hipótesis; no sustituye el análisis cualitativo "
          "ni demuestra causas. Datos agregados: no se muestran resultados individuales.*"]
    return "\n".join(L)
