"""
DIAGNOS · aplicación web (Streamlit)
------------------------------------
Esta es la parte visual. Toda la lógica de análisis está en motor.py.
Para ejecutarla en tu ordenador:   streamlit run app.py
"""
import io
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

import motor as m

st.set_page_config(page_title="Diagnos · People Analytics", page_icon="🩺", layout="wide")
CARPETA = Path(__file__).parent
DEMO = CARPETA / "NovaLog_datos_empleados.xlsx"
COLOR = {"Alerta": "#D64545", "Normal": "#3B7DD8", "Muestra pequeña (<10)": "#B8B8B8"}

# ---------------------------------------------------------------------------
# BARRA LATERAL: datos, fecha, umbrales y filtros
# ---------------------------------------------------------------------------
st.sidebar.title("🩺 Diagnos")
st.sidebar.caption("Del dato al diagnóstico, del diagnóstico a la acción.")

fuente = st.sidebar.radio("1. Datos de la empresa", ["Datos de demostración (NovaLog)", "Subir mi archivo"])
if fuente == "Subir mi archivo":
    subido = st.sidebar.file_uploader("CSV o Excel con la estructura de la plantilla", type=["csv", "xlsx"])
    if subido is None:
        st.title("🩺 Diagnos")
        st.info("⬅️ Sube un archivo CSV o Excel. Puedes descargar la plantilla en la pestaña **1 · Datos** "
                "usando primero los datos de demostración.")
        st.stop()
    contenido, nombre = subido.getvalue(), subido.name
else:
    contenido, nombre = DEMO.read_bytes(), DEMO.name

corte = st.sidebar.date_input("2. Fecha de corte (fin del periodo de 12 meses)", value=date(2026, 11, 30))

with st.sidebar.expander("3. ⚙️ Umbrales de alerta (configurables)"):
    umbrales = {}
    for clave, k in m.KPIS.items():
        umbrales[clave] = st.number_input(f"{k['nombre']} ({'máx.' if k['malo'] == 'alto' else 'mín.'} {k['unidad']})",
                                          value=float(k["umbral"]), step=1.0, key=f"u_{clave}")


@st.cache_data(show_spinner="Revisando la calidad de los datos…")
def preparar(contenido, nombre):
    bruto = m.cargar(io.BytesIO(contenido), nombre)
    limpio, informe, resumen = m.limpiar(bruto)
    return bruto, limpio, informe, resumen


try:
    bruto, df, informe_calidad, resumen = preparar(contenido, nombre)
except ValueError as e:
    st.error(f"No se ha podido leer el archivo: {e}")
    st.stop()

st.sidebar.markdown("**4. Filtros**")
filtros = {}
for col in ["Departamento", "Sede", "Turno", "Nivel"]:
    filtros[col] = st.sidebar.multiselect(col, sorted(df[col].dropna().unique()), placeholder="Todos")
dff = df.copy()
for col, valores in filtros.items():
    if valores:
        dff = dff[dff[col].isin(valores)]
dff = dff.reset_index(drop=True)
if len(dff) < m.MUESTRA_MIN:
    st.warning("El filtro deja menos de 10 personas: no hay datos suficientes para analizar.")
    st.stop()


@st.cache_data(show_spinner="Analizando y cruzando variables…")
def analizar(dff, corte, umbrales_tuple):
    u = dict(umbrales_tuple)
    return m.diagnosticar(dff, corte, u)


dx = analizar(dff, pd.Timestamp(corte), tuple(umbrales.items()))
emp = dx["empresa"]
n_alertas = sum(m.estado_kpi(c, emp[c], umbrales) == "alerta" for c in m.KPIS)

# ---------------------------------------------------------------------------
# CABECERA
# ---------------------------------------------------------------------------
st.title("🩺 Diagnos · People Analytics")
st.caption(f"Archivo: {nombre} · Periodo analizado: 12 meses hasta el {corte:%d/%m/%Y}"
           + (" · **Filtros activos**" if any(filtros.values()) else ""))
c1, c2, c3, c4 = st.columns(4)
c1.metric("Empleados analizados", len(dff))
c2.metric("Calidad del dato", m.fmt(resumen["calidad"], 0, "%"))
c3.metric("Indicadores en alerta", f"{n_alertas} de {len(m.KPIS)}")
c4.metric("Focos detectados", len(dx["hallazgos"]))

tabs = st.tabs(["1 · Datos", "2 · Calidad", "3 · Indicadores", "4 · Dashboard", "5 · 🩺 Diagnóstico", "6 · Plan de acción"])

# ---------------------------------------------------------------------------
# 1. DATOS
# ---------------------------------------------------------------------------
with tabs[0]:
    st.subheader("Datos cargados")
    st.write(f"El archivo contiene **{len(bruto)} filas** y **{bruto.shape[1]} columnas**. "
             "Así llegan los datos, antes de la limpieza:")
    st.dataframe(bruto.head(100), use_container_width=True, height=280)
    st.subheader("Estructura que necesita Diagnos")
    dicc = pd.DataFrame([
        ("ID_Empleado", "Código anónimo", "Plantilla"), ("Departamento / Sede / Nivel", "Texto", "Plantilla"),
        ("Genero, Edad", "Texto / número", "Diversidad"), ("Fecha_Alta, Fecha_Baja, Estado, Motivo_Salida", "Fecha / texto", "Rotación"),
        ("Tipo_Contrato, Modalidad, Turno", "Texto", "Organización"), ("Responsable", "Código anónimo del mando", "Liderazgo"),
        ("Salario_Anual", "€ brutos/año", "Compensación"), ("Horas_Extra_Mes", "Horas/mes", "Carga de trabajo"),
        ("Dias_Absentismo, Episodios_Ausencia", "Días y nº de ausencias en 12 meses", "Absentismo"),
        ("Desempeno, Horas_Formacion, Promocion_2_Anios", "0-10 / horas / Sí-No", "Talento"),
        ("Engagement, Recomendaria_0_10", "Encuesta 0-10", "Engagement y eNPS"),
    ], columns=["Campos", "Formato", "Área"])
    st.dataframe(dicc, hide_index=True, use_container_width=True)
    plantilla = pd.DataFrame(columns=m.COLUMNAS).to_csv(index=False).encode("utf-8-sig")
    st.download_button("⬇️ Descargar plantilla vacía (CSV)", plantilla, "plantilla_diagnos.csv", "text/csv")

# ---------------------------------------------------------------------------
# 2. CALIDAD
# ---------------------------------------------------------------------------
with tabs[1]:
    st.subheader("Auditoría de calidad del dato")
    a, b, c = st.columns(3)
    a.metric("Registros recibidos", resumen["n_inicial"])
    b.metric("Registros válidos tras la limpieza", resumen["n_final"])
    c.metric("Puntuación de calidad", m.fmt(resumen["calidad"], 0, "%"))
    if resumen["calidad"] < 90:
        st.warning("Más del 10 % de los registros tenía algún problema. El diagnóstico es válido, "
                   "pero conviene corregir los datos en origen.")
    st.write("**Principio de Diagnos: no inventamos datos.** Los valores que faltan no se rellenan con medias; "
             "se excluyen solo del indicador al que afectan.")
    if len(informe_calidad):
        st.dataframe(informe_calidad, hide_index=True, use_container_width=True)
    else:
        st.success("No se han detectado problemas de calidad.")

# ---------------------------------------------------------------------------
# 3. INDICADORES
# ---------------------------------------------------------------------------
@st.cache_data
def tabla_por(dff, dim, corte):
    filas = []
    for v, g in dff.groupby(dim):
        if v == "Sin informar":
            continue   # registros sin departamento: no forman un grupo real
        k = m.indicadores(g, corte, con_brecha=False)
        k[dim] = v
        filas.append(k)
    return pd.DataFrame(filas)


with tabs[2]:
    st.subheader("Los 10 indicadores")
    st.caption("🔴 = supera el umbral de alerta · 🟢 = dentro del rango. Los umbrales se cambian en la barra lateral.")
    area_actual = None
    cols = None
    for i, (clave, k) in enumerate(m.KPIS.items()):
        if k["area"] != area_actual:
            area_actual = k["area"]
            st.markdown(f"**{area_actual}**")
            cols = st.columns(3)
            j = 0
        est = m.estado_kpi(clave, emp[clave], umbrales)
        icono = "🔴" if est == "alerta" else ("🟢" if est == "ok" else "⚪")
        with cols[j % 3]:
            with st.container(border=True):
                st.metric(f"{icono} {k['nombre']}", m.fmt(emp[clave], 1, k["unidad"]))
                st.caption(f"Umbral: {'>' if k['malo'] == 'alto' else '<'} {m.fmt(umbrales[clave], 1, k['unidad'])}")
        j += 1

    st.subheader("Indicadores por departamento")
    t = tabla_por(dff, "Departamento", pd.Timestamp(corte))
    claves = [c for c in m.KPIS if c != "brecha"]
    vista = t[["Departamento", "n"] + claves].rename(columns={c: m.KPIS[c]["nombre"] for c in claves} | {"n": "Personas"})

    def colorear(col):
        clave = next((c for c in claves if m.KPIS[c]["nombre"] == col.name), None)
        if clave is None:
            return [""] * len(col)
        return ["background-color: #F8D7D7" if m.estado_kpi(clave, v, umbrales) == "alerta" else "" for v in col]

    vista = vista[vista["Departamento"] != "Sin informar"]
    st.dataframe(vista.style.apply(colorear).format(precision=1, decimal=","), hide_index=True, use_container_width=True)

# ---------------------------------------------------------------------------
# 4. DASHBOARD
# ---------------------------------------------------------------------------
with tabs[3]:
    st.subheader("Explorar los indicadores")
    d1, d2 = st.columns(2)
    dims_vista = ["Departamento", "Sede", "Turno", "Nivel", "Tipo_Contrato", "Modalidad", "Responsable", "Genero"]
    dim = d1.selectbox("Ver por", dims_vista, format_func=m.et)
    kpi = d2.selectbox("Indicador", [c for c in m.KPIS if c != "brecha"], format_func=lambda c: m.KPIS[c]["nombre"])
    t = tabla_por(dff, dim, pd.Timestamp(corte))
    den = m.DENOMINADOR.get(kpi, "n")
    t["Estado"] = [("Muestra pequeña (<10)" if n < m.MUESTRA_MIN else
                    ("Alerta" if m.estado_kpi(kpi, v, umbrales) == "alerta" else "Normal"))
                   for v, n in zip(t[kpi], t[den])]
    t["Personas"] = t[den]
    fig = px.bar(t.sort_values(kpi, ascending=False), x=dim, y=kpi, color="Estado", color_discrete_map=COLOR,
                 hover_data={"Personas": True}, labels={kpi: m.KPIS[kpi]["nombre"], dim: m.et(dim)}, text_auto=".1f")
    fig.add_hline(y=umbrales[kpi], line_dash="dash", line_color="#D64545", annotation_text="Umbral")
    fig.add_hline(y=emp[kpi], line_dash="dot", line_color="#555555", annotation_text="Media",
                  annotation_position="bottom right")
    fig.update_layout(height=420, legend_title_text="", margin=dict(t=30), separators=",.")
    st.plotly_chart(fig, use_container_width=True)
    st.caption("Las barras grises tienen menos de 10 personas: Diagnos no saca conclusiones de ellas.")

    st.subheader("¿Qué indicadores se mueven juntos?")
    e1, e2 = st.columns(2)
    eje_x = e1.selectbox("Eje horizontal", ["horas_extra", "formacion", "engagement", "absentismo"],
                         format_func=lambda c: m.KPIS[c]["nombre"])
    eje_y = e2.selectbox("Eje vertical", ["absentismo", "rotacion", "engagement", "enps"], index=0,
                         format_func=lambda c: m.KPIS[c]["nombre"])
    g2 = t[t["n"] >= m.MUESTRA_MIN]
    fig2 = px.scatter(g2, x=eje_x, y=eje_y, size="n", text=dim, size_max=40,
                      labels={eje_x: m.KPIS[eje_x]["nombre"], eje_y: m.KPIS[eje_y]["nombre"]})
    fig2.update_traces(textposition="top center", marker_color="#3B7DD8")
    fig2.update_layout(height=420, separators=",.")
    st.plotly_chart(fig2, use_container_width=True)
    st.caption("Cada burbuja es un grupo (tamaño = nº de personas). Que dos indicadores vayan juntos "
               "**no demuestra** que uno cause el otro.")

    f1, f2 = st.columns(2)
    with f1:
        st.subheader("Motivos de salida")
        ini, fin = m.periodo(pd.Timestamp(corte))
        sal = dff[dff["Fecha_Baja"].between(ini, fin) & dff["fiable_rotacion"] & (dff["Departamento"] != "Sin informar")]
        if len(sal):
            mot = sal.groupby([dim, "Motivo_Salida"]).size().reset_index(name="Salidas")
            fig3 = px.bar(mot, x="Salidas", y=dim, color="Motivo_Salida", orientation="h",
                          labels={dim: m.et(dim), "Motivo_Salida": "Motivo"})
            fig3.update_layout(height=380, legend_title_text="", separators=",.")
            st.plotly_chart(fig3, use_container_width=True)
        else:
            st.info("No hay salidas en el periodo.")
    with f2:
        st.subheader("Composición del eNPS")
        r = dff.dropna(subset=["Recomendaria_0_10"]).copy()
        r = r[r[dim] != "Sin informar"]
        tam = r.groupby(dim).size()
        r = r[r[dim].isin(tam[tam >= m.MUESTRA_MIN].index)]   # solo grupos con al menos 10 respuestas
        r["Tipo"] = pd.cut(r["Recomendaria_0_10"], [-1, 6, 8, 10], labels=["Detractores (0-6)", "Pasivos (7-8)", "Promotores (9-10)"])
        comp = (r.groupby([dim, "Tipo"], observed=False).size() / r.groupby(dim).size() * 100).reset_index(name="%")
        fig4 = px.bar(comp, x="%", y=dim, color="Tipo", orientation="h", labels={dim: m.et(dim)},
                      color_discrete_map={"Detractores (0-6)": "#D64545", "Pasivos (7-8)": "#CFCFCF", "Promotores (9-10)": "#2E9E5B"})
        fig4.update_layout(height=380, legend_title_text="", separators=",.")
        st.plotly_chart(fig4, use_container_width=True)
        st.caption("Solo grupos con al menos 10 respuestas.")

    st.subheader("Equidad salarial por nivel")
    br = m.brecha_por_nivel(dff)
    if len(br):
        st.dataframe(br.style.format({"Salario medio H": lambda v: m.fmt(v, 0, "€"), "Salario medio M": lambda v: m.fmt(v, 0, "€"),
                                      "Brecha (%)": lambda v: m.fmt(v, 1, "%")}),
                     hide_index=True, use_container_width=True)
        st.caption("Brecha positiva = los hombres cobran más; negativa = las mujeres cobran más. Solo niveles con ≥ 5 personas de cada género.")
    else:
        st.info("No hay personas suficientes de cada género por nivel para calcular la brecha.")

# ---------------------------------------------------------------------------
# 5. DIAGNÓSTICO
# ---------------------------------------------------------------------------
with tabs[4]:
    st.subheader("Diagnóstico automático")
    st.markdown("Diagnos cruza los indicadores por departamento, turno, sede, nivel, contrato, modalidad y responsable, "
                "localiza **dónde se concentra** cada problema y lo explica con tres niveles de evidencia:  \n"
                "🟢 **Lo que muestran los datos** · 🟡 **Hipótesis a comprobar** (no demostradas) · 🔴 **Límites**: lo que no se puede concluir")
    if not dx["hallazgos"]:
        st.success("No se detectan focos de problemas con los umbrales actuales.")
    for i, h in enumerate(dx["hallazgos"], 1):
        icono = {"Alta": "🔴", "Media": "🟠", "Baja": "🟡"}[h["prioridad"]]
        with st.container(border=True):
            st.markdown(f"### {i}. {h['grupo']}")
            st.caption(f"{h['n']} personas · Prioridad {icono} {h['prioridad']}")
            st.markdown("**🟢 Lo que muestran los datos**")
            st.markdown("\n".join(f"- {d}" for d in h["datos"]))
            st.markdown("**🟡 Hipótesis a comprobar**")
            if h["hipotesis"]:
                for x in h["hipotesis"]:
                    st.markdown(f"- {x['texto']}  \n  *🔎 Cómo comprobarlo:* {x['comprobar']}")
            else:
                st.markdown("- Ninguna con los datos disponibles.")
            st.markdown("**🔴 Límites**")
            st.markdown("\n".join(f"- {x}" for x in h["limites"]))

    if dx["brecha"]:
        b = dx["brecha"]
        with st.container(border=True):
            st.markdown("### ⚖️ Equidad salarial")
            st.markdown(f"- 🟢 {b['dato']}\n- {'🟡' if b['alerta'] else '🟢'} {b['lectura']}\n- 🔴 {b['limite']}")

    if dx["avisos"]:
        with st.container(border=True):
            st.markdown("### ❔ Señales no concluyentes")
            st.caption("Grupos que llaman la atención, pero con tan pocas personas que no permiten sacar conclusiones.")
            st.markdown("\n".join(f"- {a}" for a in dx["avisos"]))

# ---------------------------------------------------------------------------
# 6. PLAN DE ACCIÓN
# ---------------------------------------------------------------------------
with tabs[5]:
    st.subheader("Plan de acción priorizado")
    st.caption("Ordenado por gravedad, número de personas afectadas e impacto para el negocio. "
               "Cada acción empieza por **comprobar la hipótesis**: Diagnos orienta, no sustituye el análisis de las personas.")
    if len(dx["plan"]):
        st.dataframe(dx["plan"], use_container_width=True)
    else:
        st.info("No hay acciones prioritarias con los umbrales actuales.")
    informe = m.informe_markdown(dx, resumen, umbrales, nombre.rsplit(".", 1)[0])
    st.download_button("⬇️ Descargar informe completo (Markdown)", informe.encode("utf-8"), "informe_diagnos.md", "text/markdown")
    if len(dx["plan"]):
        st.download_button("⬇️ Descargar plan de acción (CSV)", dx["plan"].to_csv().encode("utf-8-sig"),
                           "plan_de_accion.csv", "text/csv")
