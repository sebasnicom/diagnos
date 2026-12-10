"""Genera la base sintética del Caso Analista 4 (empresa ficticia, sin datos reales).
Patrones escondidos a propósito (para que el motor de diagnóstico los encuentre):
  P1 Absentismo concentrado en Operaciones - turno Noche (+ horas extra, - engagement)
  P2 Rotación temprana en Atención al Cliente (<12 meses, temporales, salario bajo, poca formación)
  P3 Fuga de talento en IT (alto desempeño sin promoción)
  P4 Equipo de un responsable (R07, Comercial) con engagement bajo y salidas por liderazgo
  P5 Trampa de muestra pequeña: Finanzas-Barcelona (n=6) con una baja larga que dispara la media
  Sin patrón: no hay brecha salarial por género (la app debe decir que no hay evidencia)
Además se añaden errores de calidad (duplicados, vacíos, formatos, incoherencias).
"""
import numpy as np, pandas as pd
from datetime import date, timedelta

rng = np.random.default_rng(17)
CORTE = date(2026, 11, 30)          # fecha de extracción de los datos
INI_PERIODO = date(2025, 12, 1)     # periodo analizado: últimos 12 meses

plan = [  # departamento, n, sedes
    ("Comercial", 60, ["Madrid", "Barcelona", "Valencia"]),
    ("Operaciones", 80, ["Valencia", "Madrid"]),
    ("Atención al Cliente", 55, ["Madrid", "Barcelona"]),
    ("Marketing", 35, ["Madrid", "Barcelona"]),
    ("IT", 40, ["Madrid", "Barcelona"]),
    ("Finanzas", 30, ["Madrid", "Barcelona"]),
]
resp = {"Comercial": ["R05", "R06", "R07"], "Operaciones": ["R01", "R02", "R03"],
        "Atención al Cliente": ["R08", "R09"], "Marketing": ["R10"], "IT": ["R11"],
        "Finanzas": ["R13", "R14"]}
sal_base = {"Comercial": 33000, "Operaciones": 27500, "Atención al Cliente": 24500,
            "Marketing": 36000, "IT": 44000, "Finanzas": 40000}

def clip(x, a, b): return float(np.clip(x, a, b))

rows, i = [], 1
for dep, n, sedes in plan:
    for k in range(n):
        r = {}
        r["ID_Empleado"] = f"E{i:03d}"; i += 1
        r["Departamento"] = dep
        if dep == "Finanzas":
            sede = "Barcelona" if k < 6 else "Madrid"          # P5: grupo de 6
        else:
            sede = rng.choice(sedes)
        r["Sede"] = sede
        r["Nivel"] = rng.choice(["Operativo", "Técnico", "Mando intermedio"], p=[.55, .33, .12])
        r["Genero"] = rng.choice(["Mujer", "Hombre"], p=[.5, .5])
        edad = int(clip(rng.normal(37, 9), 21, 62))
        turno = "Mañana"
        if dep == "Operaciones": turno = ["Mañana", "Tarde", "Noche"][k % 3] if k < 72 else "Noche"
        if dep == "Atención al Cliente": turno = rng.choice(["Mañana", "Tarde"])
        r["Turno"] = turno
        r["Responsable"] = rng.choice(resp[dep])
        if dep == "Operaciones" and turno == "Noche": r["Responsable"] = "R03"

        # antigüedad (meses)
        ant = int(clip(rng.gamma(2.0, 22), 1, 180))
        if dep == "Atención al Cliente": ant = int(clip(rng.gamma(1.4, 12), 1, 120))
        contrato = "Temporal" if rng.random() < (.45 if dep == "Atención al Cliente" else .1) else "Indefinido"
        if ant > 36: contrato = "Indefinido"
        r["Tipo_Contrato"] = contrato
        r["Modalidad"] = ("Presencial" if dep in ("Operaciones", "Atención al Cliente")
                          else rng.choice(["Híbrido", "Presencial", "Remoto"], p=[.6, .25, .15]))

        nivel_f = {"Operativo": 1, "Técnico": 1.18, "Mando intermedio": 1.45}[r["Nivel"]]
        sal = sal_base[dep] * nivel_f * (1 + min(ant, 120) / 600) * rng.normal(1, .06)
        if dep == "Atención al Cliente" and ant < 12: sal *= .92
        hx = clip(rng.normal(5, 2.2), 0, 20)
        absd = clip(rng.gamma(2.2, 2.3), 0, 30)
        epis = int(clip(round(absd / rng.uniform(2, 4)), 0, 12))
        des = clip(rng.normal(7.2, .8), 4, 10)
        form = int(clip(rng.normal(16, 6), 0, 60))
        eng = clip(rng.normal(7.0, 1.3), 1, 10)
        prom = "Sí" if rng.random() < .14 else "No"
        p_baja = .10

        if dep == "Operaciones" and turno == "Noche":                       # P1
            hx = clip(rng.normal(13, 3), 4, 25); absd = clip(rng.gamma(3.5, 3.6), 2, 35)
            epis = int(clip(round(absd / rng.uniform(1.5, 2.5)), 1, 15)); eng = clip(rng.normal(4.9, 1.1), 1, 10)
            p_baja = .2
        if dep == "Atención al Cliente":                                     # P2
            form = int(clip(rng.normal(7 if ant < 12 else 12, 3), 0, 40))
            if ant < 12: p_baja, eng = .42, clip(rng.normal(6.0, 1.3), 1, 10)
            else: p_baja = .14
            if contrato == "Temporal": p_baja += .12
        if dep == "IT":                                                      # P3
            des = clip(rng.normal(8.1, .7), 5, 10); prom = "Sí" if rng.random() < .05 else "No"
            p_baja = .07
            if des >= 8 and prom == "No": eng = clip(rng.normal(5.6, 1.0), 1, 10); p_baja = .36
        if r["Responsable"] == "R07":                                        # P4
            eng = clip(rng.normal(5.0, 1.0), 1, 10); p_baja = .25
        if dep == "Finanzas" and sede == "Barcelona" and k == 0:             # P5 baja larga
            absd, epis = 58.0, 1

        recom = int(clip(round(eng + 1.2 + rng.normal(0, 1.2)), 0, 10))
        r["Edad"] = edad
        alta = CORTE - timedelta(days=int(ant * 30.4))
        r["Fecha_Alta"] = alta
        baja = rng.random() < p_baja
        r["Estado"] = "Baja" if baja else "Activo"
        r["Fecha_Baja"] = None; r["Motivo_Salida"] = None
        if baja:
            fb = INI_PERIODO + timedelta(days=int(rng.integers(0, 360)))
            if fb <= alta: fb = alta + timedelta(days=int(rng.integers(20, 90)))
            if fb > CORTE: fb = CORTE - timedelta(days=3)
            r["Fecha_Baja"] = fb
            mot = rng.choice(["Mejores oportunidades", "Desarrollo profesional", "Condiciones salariales",
                              "Carga de trabajo", "Motivos personales", "Liderazgo"], p=[.25, .2, .15, .15, .15, .1])
            if dep == "Atención al Cliente": mot = rng.choice(["Condiciones salariales", "Mejores oportunidades", "Carga de trabajo"])
            if dep == "IT": mot = rng.choice(["Desarrollo profesional", "Mejores oportunidades"], p=[.7, .3])
            if r["Responsable"] == "R07": mot = rng.choice(["Liderazgo", "Mejores oportunidades"], p=[.7, .3])
            if dep == "Operaciones" and turno == "Noche": mot = rng.choice(["Carga de trabajo", "Motivos personales"], p=[.7, .3])
            r["Motivo_Salida"] = mot
        r["Salario_Anual"] = int(round(sal, -2))
        r["Horas_Extra_Mes"] = round(hx, 1)
        r["Dias_Absentismo"] = round(absd, 1)
        r["Episodios_Ausencia"] = epis
        r["Desempeno"] = round(des, 1)
        r["Horas_Formacion"] = form
        r["Engagement"] = round(eng, 1)
        r["Recomendaria_0_10"] = recom
        r["Promocion_2_Anios"] = prom
        rows.append(r)

cols = ["ID_Empleado", "Departamento", "Sede", "Nivel", "Genero", "Edad", "Fecha_Alta", "Estado", "Fecha_Baja",
        "Motivo_Salida", "Tipo_Contrato", "Modalidad", "Turno", "Responsable", "Salario_Anual", "Horas_Extra_Mes",
        "Dias_Absentismo", "Episodios_Ausencia", "Desempeno", "Horas_Formacion", "Engagement",
        "Recomendaria_0_10", "Promocion_2_Anios"]
df = pd.DataFrame(rows)[cols]
limpio = df.copy()

# ---------- errores de calidad (a propósito) ----------
df = df.astype(object)
fmt = lambda d: d.isoformat() if isinstance(d, date) else d
for c in ["Fecha_Alta", "Fecha_Baja"]: df[c] = df[c].map(fmt)
log = []
def put(idx, col, val, tipo):
    log.append((df.at[idx, "ID_Empleado"], col, str(df.at[idx, col]), str(val), tipo)); df.at[idx, col] = val
idx = rng.permutation(len(df))
j = iter(idx)
for _ in range(8):  put(next(j), "Engagement", None, "Valor ausente")
for _ in range(4):  put(next(j), "Salario_Anual", None, "Valor ausente")
for _ in range(5):  put(next(j), "Recomendaria_0_10", None, "Valor ausente")
for _ in range(2):  put(next(j), "Departamento", None, "Valor ausente")
for bien, mal in [("Operaciones", "operaciones"), ("IT", " IT "), ("Atención al Cliente", "Atencion al cliente"),
                  ("Comercial", "COMERCIAL"), ("Marketing", "marketing ")]:
    cand = [x for x in idx[::-1] if df.at[x, "Departamento"] == bien]
    put(cand[0], "Departamento", mal, "Formato incorrecto")
for _ in range(3):
    k = next(j); s = df.at[k, "Salario_Anual"]
    if s is not None: put(k, "Salario_Anual", f"{int(s):,} €".replace(",", "."), "Formato incorrecto")
for _ in range(3):
    k = next(j); put(k, "Desempeno", str(df.at[k, "Desempeno"]).replace(".", ","), "Formato incorrecto")
for _ in range(6):
    k = next(j); d = date.fromisoformat(df.at[k, "Fecha_Alta"]); put(k, "Fecha_Alta", d.strftime("%d/%m/%Y"), "Formato incorrecto")
bajas = [x for x in idx if df.at[x, "Estado"] == "Baja"]
for k in bajas[:2]:
    put(k, "Fecha_Baja", (date.fromisoformat(df.at[k, "Fecha_Alta"]) - timedelta(days=200)).isoformat()
        if "-" in df.at[k, "Fecha_Alta"] else df.at[k, "Fecha_Baja"], "Incoherencia: baja anterior al alta")
activos = [x for x in idx if df.at[x, "Estado"] == "Activo"]
for k in activos[:2]: put(k, "Fecha_Baja", "2026-06-15", "Incoherencia: activo con fecha de baja")
put(bajas[2], "Fecha_Baja", None, "Incoherencia: baja sin fecha")
put(activos[2], "Edad", 17, "Valor fuera de rango"); put(activos[3], "Edad", 99, "Valor fuera de rango")
put(activos[4], "Horas_Formacion", -10, "Valor fuera de rango"); put(activos[5], "Horas_Formacion", -4, "Valor fuera de rango")
put(activos[6], "Engagement", 12, "Valor fuera de rango")
# duplicados exactos (6) y 2 IDs repetidos con datos distintos
dups = df.iloc[idx[60:66]].copy()
conf = df.iloc[idx[70:72]].copy(); conf["Salario_Anual"] = [31000, 52000]; conf["Engagement"] = [3.1, 9.4]
for _, rr in dups.iterrows(): log.append((rr["ID_Empleado"], "(fila entera)", "", "", "Duplicado exacto"))
for _, rr in conf.iterrows(): log.append((rr["ID_Empleado"], "(fila entera)", "", "", "ID repetido con datos distintos"))
sucio = pd.concat([df, dups, conf]).sample(frac=1, random_state=3).reset_index(drop=True)

dicc = pd.DataFrame([
 ("ID_Empleado", "Texto", "Código anónimo del empleado (E001…)", "Plantilla"),
 ("Departamento", "Texto", "Comercial, Operaciones, Atención al Cliente, Marketing, IT, Finanzas", "Plantilla"),
 ("Sede", "Texto", "Madrid, Barcelona, Valencia", "Plantilla"),
 ("Nivel", "Texto", "Operativo, Técnico, Mando intermedio", "Plantilla"),
 ("Genero", "Texto", "Mujer / Hombre", "Diversidad"),
 ("Edad", "Número", "Años (rango válido 18-70)", "Plantilla / Diversidad"),
 ("Fecha_Alta", "Fecha", "Fecha de incorporación (AAAA-MM-DD)", "Rotación"),
 ("Estado", "Texto", "Activo / Baja a fecha de corte (30/11/2026)", "Rotación"),
 ("Fecha_Baja", "Fecha", "Fecha de salida; vacía si está activo", "Rotación"),
 ("Motivo_Salida", "Texto", "Motivo declarado en la entrevista de salida", "Rotación"),
 ("Tipo_Contrato", "Texto", "Indefinido / Temporal", "Plantilla"),
 ("Modalidad", "Texto", "Presencial / Híbrido / Remoto", "Plantilla"),
 ("Turno", "Texto", "Mañana / Tarde / Noche", "Asistencia"),
 ("Responsable", "Texto", "Código anónimo del mando directo (R01…R14)", "Liderazgo"),
 ("Salario_Anual", "Número", "Salario bruto anual en €", "Compensación"),
 ("Horas_Extra_Mes", "Número", "Media de horas extra al mes (últimos 12 meses)", "Asistencia / Carga"),
 ("Dias_Absentismo", "Número", "Días de ausencia no planificada en los últimos 12 meses", "Absentismo"),
 ("Episodios_Ausencia", "Número", "Nº de ausencias distintas (permite separar bajas largas de ausencias cortas repetidas)", "Absentismo"),
 ("Desempeno", "Número", "Evaluación de desempeño 0-10", "Desempeño"),
 ("Horas_Formacion", "Número", "Horas de formación recibidas en los últimos 12 meses", "Talento y formación"),
 ("Engagement", "Número", "Puntuación de la encuesta de compromiso 0-10", "Engagement"),
 ("Recomendaria_0_10", "Número", "¿Recomendarías la empresa como lugar para trabajar? 0-10 (base del eNPS)", "Engagement / eNPS"),
 ("Promocion_2_Anios", "Texto", "Sí / No: promocionado en los últimos 2 años", "Desarrollo"),
], columns=["Campo", "Tipo", "Descripción y valores válidos", "Área de People Analytics"])

errores = pd.DataFrame(log, columns=["ID_Empleado", "Campo", "Valor original", "Valor erróneo", "Tipo de error"])
with pd.ExcelWriter("NovaLog_datos_empleados.xlsx") as w:
    sucio.to_excel(w, sheet_name="Empleados", index=False)
    dicc.to_excel(w, sheet_name="Diccionario", index=False)
sucio.to_csv("NovaLog_datos_empleados.csv", index=False, encoding="utf-8-sig")
errores.to_csv("errores_introducidos.csv", index=False)
limpio.to_csv("datos_limpios_referencia.csv", index=False)
print(sucio.shape, len(errores)); print(errores["Tipo de error"].value_counts())
