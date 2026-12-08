"""Dashboard del gemelo digital de la Kawasaki Z400.

Ejecutar:  .venv\\Scripts\\streamlit run app.py
"""
from __future__ import annotations

import json
import os
import urllib.request
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components
from plotly.subplots import make_subplots

from gemelo_z400 import CARGAS, ESTILOS, RUTAS_SINTETICAS, GemeloZ400, cargar_gpx, crear_escenario, ruta_sintetica
from gemelo_z400.dinamica import resumen
from gemelo_z400.gemelo import DATOS
from gemelo_z400.vista3d import html_vista3d
from gemelo_z400.viajes import es_simulado

CARPETA_GPX = DATOS / "rutas"
CARPETA_GPX.mkdir(exist_ok=True)
COLOR_NIVEL = {"cambiar": "🔴", "atención": "🟠", "sin datos": "⚪", "ok": "🟢", "info": "🔵"}
API_GEMELO = os.environ.get("GD_API_GEMELO", "http://localhost:8082")
REPOSTAJES = DATOS / "repostajes.csv"


def api(base: str, ruta: str, metodo: str = "GET"):
    """Lee una API de los servicios del gemelo. Devuelve None si el servicio no responde."""
    try:
        req = urllib.request.Request(base + ruta, method=metodo, data=b"" if metodo == "POST" else None)
        with urllib.request.urlopen(req, timeout=3) as r:
            return json.loads(r.read())["datos"]
    except (OSError, ValueError, KeyError):
        return None


def origen(fuente: str | None) -> str:
    return "🧪 Simulador" if es_simulado(fuente) else "🏍️ Moto (OwnTracks)"


# ---------- Estado de la app ----------
def gemelo() -> GemeloZ400:
    if "gemelo" not in st.session_state:
        st.session_state.gemelo = GemeloZ400()
    return st.session_state.gemelo


def recargar():
    st.session_state.pop("gemelo", None)
    st.cache_data.clear()
    st.rerun()


def cargar_ruta(nombre: str):
    if nombre in RUTAS_SINTETICAS:
        return ruta_sintetica(nombre)
    return cargar_gpx(CARPETA_GPX / f"{nombre}.gpx")


@st.cache_data(show_spinner=False)
def simular_cache(ruta_nombre: str, estilo: str, clima: str, carga: str, factor: float):
    g = gemelo()
    esc = crear_escenario(estilo, clima, carga)
    df = g.simular(cargar_ruta(ruta_nombre), esc)
    res = resumen(df)
    return df, res, g.factores_uso(res, esc)


g = gemelo()
lectura = g.estado["ultima_lectura"]

# ---------- Barra lateral: escenario ----------

st.title("Gemelo digital · Kawasaki Z400")
st.caption(f"Matriculada el {date.fromisoformat(g.estado['matricula_fecha']):%d/%m/%Y} · {g.edad_anios():.1f} años")
est = api(API_GEMELO, "/api/estado")
tab_estado, tab_3d, tab_viajes, tab_rep, tab_sim, tab_sync = st.tabs(
    ["📋 Estado y recomendaciones", "🏍️ Vista 3D", "🧭 Viajes", "⛽ Repostajes y validación",
     "🛣️ Simulación de rutas", "🔧 Registrar mantenimiento"])


# ---------- 1. Estado y recomendaciones ----------
with tab_estado:
    if est:
        rec = est["recomendacion"]
        caja = {"cambiar": st.error, "atención": st.warning}.get(rec["nivel"], st.success)
        caja(f"**Recomendación del gemelo** · {rec['v']}  \n_Basada en: {rec['basado_en'] or 'estado actual'}_")
    else:
        st.info("Los servicios del gemelo no responden (¿está levantado `docker compose up`?). "
                "Se muestra el cálculo local con el perfil de uso que elijas.")

    c1, c2, c3, c4 = st.columns(4)
    odo = est["odometro_estimado"] if est else lectura["odometro_km"]
    c1.metric("Odómetro estimado", f"{odo:,} km".replace(",", "."),
              f"+{est['km_gps_desde_lectura']} km GPS" if est else None, delta_color="off")
    c2.metric("Consumo medio real", f"{lectura['consumo_medio_km_l']} km/L",
              f"{100 / lectura['consumo_medio_km_l']:.2f} L/100 km", delta_color="off")
    c3.metric("Uso medio (km/año)", f"{g.estado['uso']['km_anuales']:,}".replace(",", "."),
              help="km del odómetro divididos entre los años desde la matriculación. "
                   "Sirve para prever en qué fecha se llegará al límite de km de cada componente.")
    c4.metric("Viajes de la moto", est["viajes"] if est else "—",
              (f"{est.get('viajes_simulados', 0)} simulados (no cuentan)") if est else None,
              delta_color="off")

    st.subheader("Mantenimiento predictivo")
    if est:
        f = est["factores_uso"]
        st.caption(f"Factores de uso {est['fuente_factores']}: neumáticos ×{f['neumatico']:.2f}, "
                   f"frenos ×{f['frenos']:.2f}, cadena ×{f['cadena']:.2f}.")
        m = pd.DataFrame(est["mantenimiento"])
        for r in est["recomendaciones"]:
            (st.error if r["nivel"] == "cambiar" else st.warning if r["nivel"] == "atención" else st.info)(
                f"**{r['fmeca']} · {r['modo']}** ({r['elemento']}) — {r['recomendacion']}  \n"
                f"_Basado en: {r['basado_en']} · NPR {r['npr']}_")
    else:
        p1, p2, p3, p4 = st.columns(4)
        u_estilo = p1.selectbox("Estilo habitual", list(ESTILOS), index=1)
        u_clima = p2.selectbox("Clima habitual", ["seco", "lluvia"])
        u_carga = p3.selectbox("Carga habitual", list(CARGAS))
        km_anio = p4.number_input("km al año previstos", 200, 20000, int(g.estado["uso"]["km_anuales"]), 100)
        _, res_uso, fact_uso = simular_cache("Ruta tipo Vigo (sintética)", u_estilo, u_clima, u_carga, g.factor_consumo)
        m = g.mantenimiento(fact_uso, km_anio)

    tabla = pd.DataFrame({
        "": m["nivel"].map(COLOR_NIVEL),
        "Componente": m["componente"],
        "Elemento": m["elemento"] if "elemento" in m else None,
        "Desgaste": m["desgaste_pct"],
        "Por": m["motivo"],
        "km desde el cambio": m["km_desde"],
        "Meses": m["meses_desde"],
        "Fecha prevista": m["fecha_prevista"],
        "km previstos": m["km_previstos"],
        "Nota": m["nota"] + m["supuesto"].map({True: " (supuesto)", False: ""}),
    })
    st.dataframe(tabla, hide_index=True, width="stretch", column_config={
        "Desgaste": st.column_config.ProgressColumn("Desgaste", format="%.0f %%", min_value=0, max_value=100),
    })

    with st.expander("Historial"):
        st.dataframe(g.historial(), hide_index=True, width="stretch")


# ---------- Viajes ----------
with tab_viajes:
    vj = api(API_GEMELO, "/api/viajes")
    if not vj:
        st.info("Sin viajes todavía (o el servicio del gemelo no responde).")
    else:
        dv = pd.DataFrame(vj).sort_values("inicio", ascending=False)
        dv["Origen"] = dv["fuente"].map(origen)
        dv["Inicio"] = pd.to_datetime(dv["inicio"], unit="s", utc=True).dt.tz_convert("Europe/Madrid").dt.strftime("%d/%m/%Y %H:%M")
        st.dataframe(dv[["Inicio", "km", "duracion_min", "vel_media_kmh", "vel_max_kmh", "litros_estimados", "km_l_estimado",
                         "factor_neumatico", "factor_frenos", "factor_cadena", "ruta_conocida", "tiempo_simulado_min",
                         "diferidos", "Origen"]].rename(columns={
            "duracion_min": "min", "vel_media_kmh": "km/h media", "vel_max_kmh": "km/h máx", "litros_estimados": "L estimados",
            "km_l_estimado": "km/L", "factor_neumatico": "f. neum.", "factor_frenos": "f. frenos", "factor_cadena": "f. cadena",
            "ruta_conocida": "Ruta conocida", "tiempo_simulado_min": "min simulados", "diferidos": "puntos Q=1"}).round(2),
            hide_index=True, width="stretch")
        st.caption("🧪 = viaje del simulador: se muestra para probar el gemelo, pero no suma al odómetro ni al desgaste.")
        sel = st.selectbox("Ver viaje", dv["id"], format_func=lambda i: f"{dv.set_index('id').loc[i, 'Inicio']} · "
                                                                       f"{dv.set_index('id').loc[i, 'km']:.1f} km")
        v = api(API_GEMELO, f"/api/viaje?id={sel}")
        if v and v.get("traza"):
            tr = pd.DataFrame(v["traza"], columns=["lat", "lon"])
            fig = go.Figure(go.Scattermap(lat=tr["lat"], lon=tr["lon"], mode="lines", line=dict(width=4)))
            fig.update_layout(map=dict(style="open-street-map", zoom=11, center=dict(lat=tr["lat"].mean(), lon=tr["lon"].mean())),
                              height=420, margin=dict(l=0, r=0, t=0, b=0))
            st.plotly_chart(fig, width="stretch")
        if est and est["validacion_tiempos"]["mae_min"] is not None:
            vt = est["validacion_tiempos"]
            st.caption(f"Validación del modelo de dinámica (tiempo de ruta, rutas conocidas): MAE {vt['mae_min']:.2f} min "
                       f"en {len(vt['viajes'])} viaje(s).")


# ---------- Repostajes y validación ----------
with tab_rep:
    st.markdown("Apunta **cada repostaje**: con dos llenos seguidos se conoce el consumo real, y el gemelo lo compara "
                "con lo que predice su modelo para los viajes GPS de ese periodo.")
    with st.form("repostaje", clear_on_submit=True):
        a, b, c, d = st.columns(4)
        f_r = a.date_input("Fecha", date.today())
        odo_r = b.number_input("ODO (km)", min_value=0, value=int(odo), step=1)
        lit_r = c.number_input("Litros", min_value=0.0, max_value=20.0, value=0.0, step=0.01)
        lleno = d.checkbox("Depósito lleno", value=True)
        nota_r = st.text_input("Nota (gasolinera, precio…)")
        if st.form_submit_button("Guardar repostaje") and lit_r > 0:
            nuevo = not REPOSTAJES.exists()
            with open(REPOSTAJES, "a", encoding="utf-8", newline="") as fch:
                if nuevo:
                    fch.write("fecha,odometro_km,litros,lleno,nota\n")
                fch.write(f"{f_r.isoformat()},{int(odo_r)},{lit_r:.2f},{int(lleno)},\"{nota_r.replace(chr(34), '')}\"\n")
            st.success("Repostaje guardado. El gemelo lo tendrá en cuenta en unos segundos.")
    if REPOSTAJES.exists():
        st.dataframe(pd.read_csv(REPOSTAJES), hide_index=True, width="stretch")
    if est:
        vc = est["validacion_consumo"]
        st.subheader("Calibración y validación del modelo de consumo")
        st.write(f"**Estado:** {vc['estado']} · factor de calibración actual **{vc['factor']:.3f}** "
                 f"({est['fuente_factor_consumo']})")
        if vc["metricas"]:
            m1, m2, m3 = st.columns(3)
            m1.metric("Intervalos de validación", vc["metricas"]["n_validacion"])
            m2.metric("MAE", f"{vc['metricas']['mae_km_l']:.2f} km/L")
            m3.metric("Error medio en litros", f"{vc['metricas']['mape_litros_pct']:.1f} %")
        if vc["intervalos"]:
            st.dataframe(pd.DataFrame(vc["intervalos"]).round(3), hide_index=True, width="stretch")

# ---------- Vista 3D ----------
with tab_3d:
    odo_txt = f"{odo:,}".replace(",", ".")
    recs = est["recomendaciones"] if est else []
    components.html(html_vista3d(m, recs, "Kawasaki Z400 · estado de los componentes",
                                 f"{odo_txt} km estimados · {date.today():%d/%m/%Y} · arrastra para girar, rueda para acercar, "
                                 "clic en una etiqueta para ver en qué se basa"), height=820)
    st.caption("Cada punto es un componente sustituible de la maqueta (Z400.*). El color indica su nivel y la etiqueta, "
               "el desgaste, la fecha prevista de cambio y la recomendación del gemelo. "
               "Modelo 3D: «Z1000 2014» de EmanuelRestrepoVelez (Sketchfab, CC BY 4.0), recoloreado; es un sustituto "
               "geométrico de la Z400.")

# ---------- 2. Simulación ----------
with tab_sim:
    st.markdown("Simula cómo se comportaría la moto en una ruta: consumo, tiempo, inclinación y desgaste. "
                "Es un **¿qué pasa si…?**: no cambia el estado real de la moto.")
    # Primero las rutas reales (GPX); la de Samil a Oia por la costa es la predeterminada
    rutas = sorted((p.stem for p in CARPETA_GPX.glob("*.gpx")), key=lambda n: (not n.startswith("Samil"), n)) \
        + list(RUTAS_SINTETICAS)
    s1, s2 = st.columns([3, 2])
    ruta_sel = s1.selectbox("Ruta", rutas)
    with s2.expander("Subir una ruta GPX"):
        st.caption("Dibuja tu ruta en gpx.studio, expórtala y súbela aquí. "
                   "Sin límites de velocidad en el fichero, se simula a 90 km/h.")
        gpx = st.file_uploader("Archivo .gpx", type=["gpx"])
        if gpx is not None:
            (CARPETA_GPX / gpx.name).write_bytes(gpx.getvalue())
            st.success(f"Ruta guardada: {Path(gpx.name).stem}")
            recargar()
    e1, e2, e3 = st.columns(3)
    estilo = e1.radio("Estilo de conducción", list(ESTILOS), index=1, horizontal=True)
    clima = e2.radio("Clima", ["seco", "lluvia"], horizontal=True)
    carga = e3.radio("Carga", list(CARGAS), horizontal=True)
    st.divider()
    df, res, fact = simular_cache(ruta_sel, estilo, clima, carga, g.factor_consumo)
    ref = g.referencia() if ruta_sel == "Ruta tipo Vigo (sintética)" else \
        simular_cache(ruta_sel, "normal", "seco", "solo", g.factor_consumo)[1]
    st.caption(f"{ruta_sel} · {res['distancia_km']:.1f} km · escenario **{estilo} · {clima} · {carga}** "
               "(las diferencias son respecto a normal · seco · solo en la misma ruta)")
    st.markdown("**Lo que se espera de esta ruta**")
    k = st.columns(5)
    k[0].metric("Distancia (km)", f"{res['distancia_km']:.1f}")
    k[1].metric("Gasolina total (L)", f"{res['litros']:.2f}", f"{res['litros'] - ref['litros']:+.2f}", delta_color="inverse",
                help=f"Consumo medio en la ruta: {res['l_100km']:.2f} L/100 km ({res['km_l']:.1f} km/L)")
    k[2].metric("Duración (min)", f"{res['tiempo_min']:.0f}", f"{res['tiempo_min'] - ref['tiempo_min']:+.0f}", delta_color="inverse")
    k[3].metric("Vel. media (km/h)", f"{res['vel_media_kmh']:.0f}")
    k[4].metric("Inclinación máx. (°)", f"{res['inclinacion_max_deg']:.0f}")

    fig = make_subplots(rows=5, cols=1, shared_xaxes=True, vertical_spacing=0.045,
                        specs=[[{}], [{"secondary_y": True}], [{}], [{}], [{}]],
                        subplot_titles=("Velocidad (km/h)", "rpm y marcha", "Inclinación en curva (°)",
                                        "Altura de la carretera sobre el mar (m)",
                                        "Combustible gastado desde la salida (L)"))
    fig.add_trace(go.Scatter(x=df["km"], y=df["velocidad_kmh"], name="Velocidad", line=dict(width=1.5)), 1, 1)
    fig.add_trace(go.Scatter(x=df["km"], y=df["rpm"], name="rpm", line=dict(width=1)), 2, 1)
    fig.add_trace(go.Scatter(x=df["km"], y=df["marcha"], name="Marcha", line=dict(width=1, shape="hv")), 2, 1, secondary_y=True)
    fig.add_trace(go.Scatter(x=df["km"], y=df["inclinacion_deg"], name="Inclinación", fill="tozeroy", line=dict(width=1)), 3, 1)
    fig.add_trace(go.Scatter(x=df["km"], y=df["cota_m"], name="Altura", line=dict(width=1.5)), 4, 1)
    fig.add_trace(go.Scatter(x=df["km"], y=df["litros_acum"], name="Combustible gastado (L)", fill="tozeroy", line=dict(width=1.5)), 5, 1)
    fig.update_layout(height=1000, margin=dict(t=40, b=20, l=10, r=10), legend=dict(orientation="h", y=-0.07))
    fig.update_xaxes(title_text="km recorridos", row=5, col=1)
    fig.update_yaxes(title_text="rpm", row=2, col=1, secondary_y=False)
    fig.update_yaxes(title_text="marcha", row=2, col=1, secondary_y=True)
    fig.update_yaxes(title_text="m", row=4, col=1)
    fig.update_yaxes(title_text="L", row=5, col=1, rangemode="tozero")
    st.plotly_chart(fig, width="stretch")

    st.caption(f"Desgaste por km respecto a la referencia: neumáticos ×{fact['neumatico']:.2f}, "
               f"frenos ×{fact['frenos']:.2f}, cadena ×{fact['cadena']:.2f}")
    st.download_button("Descargar telemetría (CSV)", df.to_csv(index=False).encode("utf-8"),
                       file_name=f"telemetria_{estilo}_{clima}_{carga}.csv".replace(" ", "_"))

    # ---------- Comparar todos los escenarios en la misma ruta ----------
    st.subheader("Comparar todos los escenarios")
    st.caption(f"Los {len(ESTILOS) * 2 * len(CARGAS)} escenarios (estilo × clima × carga) sobre: {ruta_sel}")
    filas = []
    for e in ESTILOS:
        for cl in ["seco", "lluvia"]:
            for ca in CARGAS:
                _, r, f = simular_cache(ruta_sel, e, cl, ca, g.factor_consumo)
                filas.append({"Estilo": e, "Clima": cl, "Carga": ca, "Gasolina (L)": r["litros"], "km/L": r["km_l"],
                              "L/100 km": r["l_100km"], "Tiempo (min)": r["tiempo_min"],
                              "Inclinación máx (°)": r["inclinacion_max_deg"],
                              "Desgaste neumáticos": f["neumatico"], "Desgaste frenos": f["frenos"],
                              "Desgaste cadena": f["cadena"]})
    comp = pd.DataFrame(filas)
    st.dataframe(comp.style.format(precision=2).background_gradient(
        subset=["Gasolina (L)", "L/100 km", "Desgaste neumáticos", "Desgaste frenos", "Desgaste cadena"], cmap="RdYlGn_r"),
        hide_index=True, width="stretch")
    fig2 = go.Figure()
    for cl in ["seco", "lluvia"]:
        d = comp[(comp["Clima"] == cl) & (comp["Carga"] == "solo")]
        fig2.add_bar(x=d["Estilo"], y=d["L/100 km"], name=f"{cl} · solo")
    fig2.update_layout(title="Consumo por estilo y clima", yaxis_title="L/100 km", barmode="group", height=380)
    st.plotly_chart(fig2, width="stretch")

# ---------- 4. Registrar mantenimiento ----------
with tab_sync:
    st.markdown("Registra aquí **cada mantenimiento** que se le haga a la moto. Actualiza el estado de las piezas, "
                "se añade al historial y el gemelo recalcula las recomendaciones en unos segundos.")
    with st.form("mant"):
        f_m = st.date_input("Fecha", date.today())
        odo_m = st.number_input("km de la moto (ODO)", min_value=0, value=int(lectura["odometro_km"]), step=1)
        nombres = {v["nombre"]: k for k, v in g.ficha["mantenimiento"].items() if not k.startswith("_")}
        sel = st.multiselect("Qué se ha cambiado o revisado", list(nombres))
        nota = st.text_input("Nota (taller, marca de neumático…)")
        if st.form_submit_button("Guardar mantenimiento") and sel:
            g.registrar_mantenimiento(f_m, int(odo_m), [nombres[s] for s in sel], nota)
            st.success("Mantenimiento registrado")
            recargar()
    st.caption(f"Factor de calibración del consumo actual: {g.factor_consumo:.3f} "
               "(el modelo físico multiplicado por este factor reproduce el consumo medio de la moto, 20,8 km/L).")
