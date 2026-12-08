import random
import sqlite3
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

DB = "delivery.db"
TZ = ZoneInfo("America/La_Paz")
FMT = "%Y-%m-%d %H:%M:%S"
REF = 30  # Variable de referencia: tiempo de entrega prometido (minutos)
ESTADOS = ["Recibido", "En preparación", "En camino", "Entregado"]
ZONAS = ["Centro", "Sopocachi", "Miraflores", "Zona Sur", "El Alto"]

st.set_page_config(page_title="Sistema de entrega de pedidos", page_icon="🛵", layout="wide")


def ahora():
    return datetime.now(TZ).replace(tzinfo=None)


def minutos(desde, hasta=None):
    fin = datetime.strptime(hasta, FMT) if hasta else ahora()
    return round((fin - datetime.strptime(desde, FMT)).total_seconds() / 60)


# ---------------- Base de datos ----------------
def datos_iniciales(db):
    rest = [("Pollería", "Centro"), ("Pizzería", "Sopocachi"), ("Comida típica", "Miraflores"),
            ("Hamburguesería", "Zona Sur"), ("Salteñería", "El Alto")]
    db.executemany("INSERT INTO restaurantes(nombre, zona) VALUES (?, ?)", rest)
    reps = [(f"Repartidor {i + 1}", ZONAS[i % len(ZONAS)]) for i in range(8)]
    db.executemany("INSERT INTO repartidores(nombre, zona) VALUES (?, ?)", reps)

    t = ahora()
    sql = """INSERT INTO pedidos(cliente, telefono, restaurante_id, detalle, total, zona, direccion,
             estado, repartidor_id, creado, entregado, calificacion) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)"""
    for i in range(40):
        base = (f"Cliente {i + 1}", f"7{random.randint(1000000, 9999999)}", random.randint(1, 5),
                "Pedido de prueba", random.choice([35, 48, 60, 75, 90, 120]), random.choice(ZONAS),
                "Dirección de prueba")
        rep = random.randint(1, 8)
        if i < 32:  # pedidos ya entregados (historial)
            creado = t - timedelta(hours=random.randint(2, 72), minutes=random.randint(0, 59))
            dur = random.randint(18, 55)
            nota = None if i >= 28 else (random.randint(4, 5) if dur <= REF else random.randint(2, 4))
            db.execute(sql, base + ("Entregado", rep, creado.strftime(FMT),
                                    (creado + timedelta(minutes=dur)).strftime(FMT), nota))
        else:  # pedidos en curso
            creado = t - timedelta(minutes=random.randint(3, 45))
            db.execute(sql, base + (random.choice(ESTADOS[:3]), rep, creado.strftime(FMT), None, None))


@st.cache_resource
def get_db():
    db = sqlite3.connect(DB, check_same_thread=False)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS restaurantes(id INTEGER PRIMARY KEY, nombre TEXT, zona TEXT);
        CREATE TABLE IF NOT EXISTS repartidores(id INTEGER PRIMARY KEY, nombre TEXT, zona TEXT);
        CREATE TABLE IF NOT EXISTS pedidos(
            id INTEGER PRIMARY KEY AUTOINCREMENT, cliente TEXT, telefono TEXT, restaurante_id INTEGER,
            detalle TEXT, total REAL, zona TEXT, direccion TEXT, estado TEXT, repartidor_id INTEGER,
            creado TEXT, entregado TEXT, calificacion INTEGER, comentario TEXT);
    """)
    if db.execute("SELECT COUNT(*) FROM restaurantes").fetchone()[0] == 0:
        datos_iniciales(db)
        db.commit()
    return db


def consulta(sql, params=()):
    return pd.read_sql_query(sql, get_db(), params=params)


def ejecutar(sql, params=()):
    cur = get_db().execute(sql, params)
    get_db().commit()
    return cur


def asignar_repartidor(zona, excluir=0):
    """Prioriza repartidores de la misma zona y con menos pedidos en curso."""
    q = """SELECT r.id, r.nombre, COUNT(p.id) AS carga FROM repartidores r
           LEFT JOIN pedidos p ON p.repartidor_id = r.id AND p.estado != 'Entregado'
           WHERE r.id != ? GROUP BY r.id ORDER BY (r.zona = ?) DESC, carga ASC LIMIT 1"""
    return get_db().execute(q, (excluir, zona)).fetchone()


BASE = """SELECT p.id AS "N°", p.cliente AS Cliente, re.nombre AS Restaurante, p.zona AS Zona,
          p.estado AS Estado, rp.nombre AS Repartidor, p.total AS "Total (Bs)",
          p.creado, p.entregado, p.calificacion
          FROM pedidos p JOIN restaurantes re ON re.id = p.restaurante_id
          LEFT JOIN repartidores rp ON rp.id = p.repartidor_id"""


def aviso(texto):
    st.session_state["aviso"] = texto
    st.rerun()


# ---------------- Interfaz ----------------
st.sidebar.title("🛵 Sistema de entrega de pedidos")
pagina = st.sidebar.radio("Módulo", ["Panel de control", "Nuevo pedido", "Gestión de pedidos",
                                     "Control de entregas", "Calificar pedido"])
st.sidebar.caption(f"Tiempo de entrega prometido: {REF} minutos")
if st.sidebar.button("Reiniciar datos de demostración"):
    db = get_db()
    db.executescript("DELETE FROM pedidos; DELETE FROM repartidores; DELETE FROM restaurantes;")
    datos_iniciales(db)
    db.commit()
    aviso("Datos de demostración reiniciados.")

if "aviso" in st.session_state:
    st.success(st.session_state.pop("aviso"))

if pagina == "Panel de control":
    st.title("Panel de control")
    d = consulta(BASE)
    ent = d[d.Estado == "Entregado"].copy()
    ent["Minutos"] = [minutos(a, b) for a, b in zip(ent.creado, ent.entregado)]
    c = st.columns(5)
    c[0].metric("Pedidos registrados", len(d))
    c[1].metric("Pedidos en curso", int((d.Estado != "Entregado").sum()))
    c[2].metric("Entregados a tiempo", f"{(ent.Minutos <= REF).mean() * 100:.0f} %" if len(ent) else "—")
    c[3].metric("Tiempo promedio", f"{ent.Minutos.mean():.0f} min" if len(ent) else "—")
    c[4].metric("Calificación promedio", f"{d.calificacion.mean():.1f} / 5" if d.calificacion.notna().any() else "—")
    izq, der = st.columns(2)
    izq.subheader("Pedidos por estado")
    izq.bar_chart(d.Estado.value_counts())
    der.subheader("Tiempo promedio de entrega por zona (min)")
    der.bar_chart(ent.groupby("Zona").Minutos.mean().round(1))

elif pagina == "Nuevo pedido":
    st.title("Registrar nuevo pedido")
    rests = consulta("SELECT id, nombre FROM restaurantes")
    with st.form("nuevo", clear_on_submit=True):
        a, b = st.columns(2)
        cliente = a.text_input("Nombre del cliente")
        telefono = b.text_input("Teléfono")
        restaurante = a.selectbox("Restaurante", rests.nombre)
        zona = b.selectbox("Zona de entrega", ZONAS)
        direccion = a.text_input("Dirección")
        total = b.number_input("Total (Bs)", min_value=1.0, value=50.0, step=1.0)
        detalle = st.text_area("Detalle del pedido")
        enviar = st.form_submit_button("Registrar pedido")
    if enviar:
        if not (cliente and direccion and detalle):
            st.error("Completa el nombre del cliente, la dirección y el detalle del pedido.")
        else:
            rid = int(rests[rests.nombre == restaurante].id.iloc[0])
            rep = asignar_repartidor(zona)
            cur = ejecutar("""INSERT INTO pedidos(cliente, telefono, restaurante_id, detalle, total, zona,
                              direccion, estado, repartidor_id, creado) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                           (cliente, telefono, rid, detalle, total, zona, direccion, "Recibido",
                            rep[0], ahora().strftime(FMT)))
            aviso(f"Pedido N° {cur.lastrowid} registrado y asignado a {rep[1]}.")

elif pagina == "Gestión de pedidos":
    st.title("Gestión de pedidos")
    act = consulta(BASE + " WHERE p.estado != 'Entregado' ORDER BY p.id DESC")
    if act.empty:
        st.info("No hay pedidos en curso. Registra uno en el módulo Nuevo pedido.")
    else:
        st.dataframe(act.drop(columns=["entregado", "calificacion"]).rename(columns={"creado": "Hora de registro"}),
                     hide_index=True)
        a, b = st.columns(2)
        pid = a.selectbox("Pedido", act["N°"])
        actual = act[act["N°"] == pid].Estado.iloc[0]
        nuevo = b.selectbox("Cambiar estado a", ESTADOS[ESTADOS.index(actual) + 1:])
        if st.button("Actualizar estado"):
            entregado = ahora().strftime(FMT) if nuevo == "Entregado" else None
            ejecutar("UPDATE pedidos SET estado = ?, entregado = ? WHERE id = ?", (nuevo, entregado, int(pid)))
            aviso(f"Pedido N° {pid} actualizado a «{nuevo}».")

elif pagina == "Control de entregas":
    st.title("Control de entregas (lazo cerrado)")
    with st.expander("¿Cómo funciona este control?"):
        st.markdown(f"""
- **Variable de referencia:** tiempo prometido de {REF} minutos.
- **Sensor:** registro de la hora y del estado de cada pedido.
- **Comparador:** compara el tiempo transcurrido con la referencia.
- **Controlador:** clasifica el pedido en a tiempo, en riesgo o retrasado.
- **Actuador:** el operador reasigna el repartidor o notifica al cliente.
- **Perturbaciones:** tráfico, bloqueos, lluvia y picos de demanda.""")
    act = consulta(BASE + " WHERE p.estado != 'Entregado'")
    if act.empty:
        st.info("No hay pedidos en curso para controlar.")
    else:
        act["Minutos"] = [minutos(x) for x in act.creado]
        act["Situación"] = act.Minutos.apply(
            lambda m: "🟢 A tiempo" if m <= 20 else ("🟡 En riesgo" if m <= REF else "🔴 Retrasado"))
        st.dataframe(act[["N°", "Cliente", "Zona", "Estado", "Repartidor", "Minutos", "Situación"]]
                     .sort_values("Minutos", ascending=False), hide_index=True)
        ret = act[act.Minutos > REF]
        if ret.empty:
            st.success("Ningún pedido supera el tiempo prometido.")
        else:
            st.subheader("Acciones correctivas")
            pid = st.selectbox("Pedido retrasado", ret["N°"])
            fila = ret[ret["N°"] == pid].iloc[0]
            a, b = st.columns(2)
            if a.button("Reasignar repartidor"):
                actual = get_db().execute("SELECT repartidor_id FROM pedidos WHERE id = ?", (int(pid),)).fetchone()[0]
                rep = asignar_repartidor(fila.Zona, actual or 0)
                ejecutar("UPDATE pedidos SET repartidor_id = ? WHERE id = ?", (rep[0], int(pid)))
                aviso(f"Pedido N° {pid} reasignado a {rep[1]}.")
            if b.button("Notificar al cliente"):
                aviso(f"Se notificó a {fila.Cliente} sobre la demora del pedido N° {pid}.")

else:
    st.title("Calificar pedido")
    st.caption("La calificación del cliente es la retroalimentación que permite mejorar el servicio.")
    pend = consulta(BASE + " WHERE p.estado = 'Entregado' AND p.calificacion IS NULL")
    if pend.empty:
        st.info("No hay pedidos entregados pendientes de calificación.")
    else:
        nombres = dict(zip(pend["N°"], pend.Cliente))
        pid = st.selectbox("Pedido entregado", pend["N°"], format_func=lambda x: f"N° {x} – {nombres[x]}")
        nota = st.slider("Calificación", 1, 5, 5)
        comentario = st.text_input("Comentario (opcional)")
        if st.button("Guardar calificación"):
            ejecutar("UPDATE pedidos SET calificacion = ?, comentario = ? WHERE id = ?", (nota, comentario, int(pid)))
            aviso(f"Calificación del pedido N° {pid} guardada.")
