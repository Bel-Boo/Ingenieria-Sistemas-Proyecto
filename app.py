"""Sistema de entrega de pedidos: con inicio de sesión y roles (usuario / admin)."""
import hashlib
import hmac
import os
import random
import sqlite3
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

# =====================================================================
# Configuración
# =====================================================================
DB = "delivery.db"
TZ = ZoneInfo("America/La_Paz")
FMT = "%Y-%m-%d %H:%M:%S"
REF = 30  # Variable de referencia: tiempo de entrega prometido (minutos)
ESTADOS = ["Recibido", "En preparación", "En camino", "Entregado"]
ICONO_ESTADO = {"Recibido": "📥", "En preparación": "🍳", "En camino": "🛵", "Entregado": "✅"}
ZONAS = ["Centro", "Sopocachi", "Miraflores", "Zona Sur", "El Alto"]
ROL_ADMIN, ROL_USUARIO = "admin", "usuario"

# Cuentas de demostración (cámbialas o bórralas antes de publicar la app)
CUENTAS_DEMO = [
    ("admin", "Administrador", ROL_ADMIN, "admin123"),
    ("cliente", "Cliente de prueba", ROL_USUARIO, "cliente123"),
]

# Módulos disponibles por rol: nombre -> ícono
MODULOS = {
    ROL_ADMIN: {
        "Panel de control": "📊",
        "Nuevo pedido": "➕",
        "Gestión de pedidos": "📋",
        "Control de entregas": "⏱️",
        "Calificaciones": "⭐",
        "Usuarios": "👥",
        "Mi cuenta": "🔑",
    },
    ROL_USUARIO: {
        "Mis pedidos": "🛵",
        "Nuevo pedido": "➕",
        "Calificar pedido": "⭐",
        "Mi cuenta": "🔑",
    },
}

st.set_page_config(page_title="Sistema de entrega de pedidos", page_icon="🛵", layout="wide")

# =====================================================================
# Estilos
# =====================================================================
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:wght@500;700;800&family=DM+Sans:wght@400;500;700&display=swap');

:root {
  --tinta: #10343C; --teal: #0E7490; --azafran: #F2A33A; --chile: #D6452F;
  --verde: #2E9E6B; --bruma: #EAF1F3; --linea: #D5E1E5; --suave: #5B7480;
}
html, body, [class*="st-"], .stApp { font-family: 'DM Sans', sans-serif; }
h1, h2, h3, .marca { font-family: 'Bricolage Grotesque', sans-serif !important; letter-spacing: -0.01em; }
h1 { color: var(--tinta); font-weight: 800 !important; }
h2, h3 { color: var(--tinta); font-weight: 700 !important; }
.block-container { padding-top: 2rem; max-width: 1250px; }

/* Barra lateral */
section[data-testid="stSidebar"] { border-right: 1px solid var(--linea); }
.marca { font-size: 1.35rem; font-weight: 800; color: var(--tinta); margin: 0 0 .75rem 0; }
.marca span { color: var(--teal); }
.chip-usuario { background: var(--bruma); border-radius: 10px; padding: .65rem .8rem; margin-bottom: 1rem; }
.chip-usuario b { color: var(--tinta); display: block; }
.chip-usuario small { color: var(--suave); }

/* Insignias */
.insignia { display: inline-block; padding: .12rem .6rem; border-radius: 999px; font-size: .78rem; font-weight: 700; }
.i-admin { background: #FDE9C9; color: #8A5300; }
.i-usuario { background: #D3EEF5; color: #08536A; }
.i-ok { background: #D7F0E3; color: #1B6B47; }
.i-riesgo { background: #FDE9C9; color: #8A5300; }
.i-tarde { background: #F9DAD4; color: #922B1A; }

/* Tarjetas de indicadores */
.kpi { background: #fff; border: 1px solid var(--linea); border-left: 5px solid var(--teal);
       border-radius: 10px; padding: .9rem 1rem; height: 100%; }
.kpi .v { font-family: 'Bricolage Grotesque', sans-serif; font-size: 1.9rem; font-weight: 800; color: var(--tinta); line-height: 1.1; }
.kpi .l { color: var(--suave); font-size: .85rem; margin-top: .2rem; }
.kpi.ok { border-left-color: var(--verde); } .kpi.aviso { border-left-color: var(--azafran); }
.kpi.alerta { border-left-color: var(--chile); }

/* Seguimiento del pedido: la línea de ruta */
.ruta { display: flex; align-items: flex-start; margin: .8rem 0 .4rem 0; }
.paso { flex: 1; text-align: center; position: relative; font-size: .8rem; color: var(--suave); }
.paso .punto { width: 30px; height: 30px; border-radius: 50%; margin: 0 auto .3rem auto; background: var(--bruma);
               border: 2px solid var(--linea); display: flex; align-items: center; justify-content: center;
               font-size: .85rem; position: relative; z-index: 2; }
.paso::before { content: ""; position: absolute; top: 14px; left: -50%; width: 100%; height: 3px; background: var(--linea); z-index: 1; }
.paso:first-child::before { display: none; }
.paso.hecho .punto { background: var(--teal); border-color: var(--teal); color: #fff; }
.paso.hecho::before, .paso.activo::before { background: var(--teal); }
.paso.activo .punto { background: var(--azafran); border-color: var(--azafran); color: var(--tinta); box-shadow: 0 0 0 5px #F2A33A33; }
.paso.activo { color: var(--tinta); font-weight: 700; }

/* Pantalla de acceso */
.portada { background: linear-gradient(135deg, var(--tinta) 0%, var(--teal) 100%); color: #fff;
           border-radius: 14px; padding: 1.6rem 1.6rem 1.4rem 1.6rem; margin-bottom: 1rem; }
.portada h1 { color: #fff; margin: 0 0 .3rem 0; font-size: 1.9rem; }
.portada p { margin: 0; opacity: .88; }
.pie-demo { color: var(--suave); font-size: .82rem; margin-top: .6rem; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# =====================================================================
# Utilidades
# =====================================================================
def ahora():
    return datetime.now(TZ).replace(tzinfo=None)


def minutos(desde, hasta=None):
    fin = datetime.strptime(hasta, FMT) if hasta else ahora()
    return round((fin - datetime.strptime(desde, FMT)).total_seconds() / 60)


def hash_clave(clave, sal=None):
    sal = sal or os.urandom(16).hex()
    h = hashlib.pbkdf2_hmac("sha256", clave.encode(), bytes.fromhex(sal), 120_000).hex()
    return f"{sal}${h}"


def clave_correcta(clave, guardada):
    sal, h = guardada.split("$")
    return hmac.compare_digest(hash_clave(clave, sal).split("$")[1], h)


def kpi(etiqueta, valor, tono=""):
    return f'<div class="kpi {tono}"><div class="v">{valor}</div><div class="l">{etiqueta}</div></div>'


def ruta(estado):
    """Línea de seguimiento del pedido (Recibido → Entregado)."""
    i = ESTADOS.index(estado)
    pasos = ""
    for k, e in enumerate(ESTADOS):
        clase = "hecho" if (k < i or estado == "Entregado") else ("activo" if k == i else "")
        marca = "✓" if clase == "hecho" else ICONO_ESTADO[e]
        pasos += f'<div class="paso {clase}"><div class="punto">{marca}</div>{e}</div>'
    return f'<div class="ruta">{pasos}</div>'


def situacion(m):
    if m <= 20:
        return "🟢 A tiempo"
    return "🟡 En riesgo" if m <= REF else "🔴 Retrasado"


def aviso(texto):
    st.session_state["aviso"] = texto
    st.rerun()


# =====================================================================
# Base de datos
# =====================================================================
def datos_iniciales(db):
    """Restaurantes, repartidores y pedidos de demostración (no toca usuarios)."""
    rest = [("Pollería", "Centro"), ("Pizzería", "Sopocachi"), ("Comida típica", "Miraflores"),
            ("Hamburguesería", "Zona Sur"), ("Salteñería", "El Alto")]
    db.executemany("INSERT INTO restaurantes(nombre, zona) VALUES (?, ?)", rest)
    reps = [(f"Repartidor {i + 1}", ZONAS[i % len(ZONAS)]) for i in range(8)]
    db.executemany("INSERT INTO repartidores(nombre, zona) VALUES (?, ?)", reps)

    demo = db.execute("SELECT id, nombre FROM usuarios WHERE usuario = 'cliente'").fetchone()
    t = ahora()
    sql = """INSERT INTO pedidos(cliente, telefono, restaurante_id, detalle, total, zona, direccion,
             estado, repartidor_id, creado, entregado, calificacion, usuario_id)
             VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)"""
    for i in range(40):
        propio = demo is not None and i % 4 == 0  # 1 de cada 4 pedidos es del cliente de prueba
        base = (demo[1] if propio else f"Cliente {i + 1}", f"7{random.randint(1000000, 9999999)}",
                random.randint(1, 5), "Pedido de prueba", random.choice([35, 48, 60, 75, 90, 120]),
                random.choice(ZONAS), "Dirección de prueba")
        rep = random.randint(1, 8)
        uid = demo[0] if propio else None
        if i < 32:  # historial entregado
            creado = t - timedelta(hours=random.randint(2, 72), minutes=random.randint(0, 59))
            dur = random.randint(18, 55)
            nota = None if i >= 28 else (random.randint(4, 5) if dur <= REF else random.randint(2, 4))
            db.execute(sql, base + ("Entregado", rep, creado.strftime(FMT),
                                    (creado + timedelta(minutes=dur)).strftime(FMT), nota, uid))
        else:  # en curso
            creado = t - timedelta(minutes=random.randint(3, 45))
            db.execute(sql, base + (random.choice(ESTADOS[:3]), rep, creado.strftime(FMT), None, None, uid))


@st.cache_resource
def get_db():
    db = sqlite3.connect(DB, check_same_thread=False)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS restaurantes(id INTEGER PRIMARY KEY, nombre TEXT, zona TEXT);
        CREATE TABLE IF NOT EXISTS repartidores(id INTEGER PRIMARY KEY, nombre TEXT, zona TEXT);
        CREATE TABLE IF NOT EXISTS usuarios(
            id INTEGER PRIMARY KEY AUTOINCREMENT, usuario TEXT UNIQUE NOT NULL, nombre TEXT NOT NULL,
            rol TEXT NOT NULL, clave TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS pedidos(
            id INTEGER PRIMARY KEY AUTOINCREMENT, cliente TEXT, telefono TEXT, restaurante_id INTEGER,
            detalle TEXT, total REAL, zona TEXT, direccion TEXT, estado TEXT, repartidor_id INTEGER,
            creado TEXT, entregado TEXT, calificacion INTEGER, comentario TEXT, usuario_id INTEGER);
    """)
    # Migración: bases creadas con la versión anterior no tienen usuario_id
    cols = [c[1] for c in db.execute("PRAGMA table_info(pedidos)")]
    if "usuario_id" not in cols:
        db.execute("ALTER TABLE pedidos ADD COLUMN usuario_id INTEGER")
    if db.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 0:
        db.executemany("INSERT INTO usuarios(usuario, nombre, rol, clave) VALUES (?,?,?,?)",
                       [(u, n, r, hash_clave(c)) for u, n, r, c in CUENTAS_DEMO])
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
          p.creado, p.entregado, p.calificacion, p.comentario, p.detalle, p.usuario_id
          FROM pedidos p JOIN restaurantes re ON re.id = p.restaurante_id
          LEFT JOIN repartidores rp ON rp.id = p.repartidor_id"""


# =====================================================================
# Autenticación
# =====================================================================
def pantalla_acceso():
    _, centro, _ = st.columns([1, 1.5, 1])
    with centro:
        st.markdown("""<div class="portada"><h1>🛵 Sistema de entrega de pedidos</h1>
            <p>Pide, sigue tu pedido en tiempo real y califica el servicio.</p></div>""",
                    unsafe_allow_html=True)
        t_in, t_new = st.tabs(["Ingresar", "Crear cuenta"])

        with t_in:
            with st.form("login"):
                usuario = st.text_input("Usuario")
                clave = st.text_input("Contraseña", type="password")
                ok = st.form_submit_button("Ingresar", type="primary", width="stretch")
            if ok:
                fila = get_db().execute("SELECT id, usuario, nombre, rol, clave FROM usuarios WHERE usuario = ?",
                                        (usuario.strip().lower(),)).fetchone()
                if fila and clave_correcta(clave, fila[4]):
                    st.session_state["user"] = {"id": fila[0], "usuario": fila[1], "nombre": fila[2], "rol": fila[3]}
                    st.rerun()
                else:
                    st.error("Usuario o contraseña incorrectos. Revisa los datos e inténtalo de nuevo.")
            st.markdown('<div class="pie-demo">Cuentas de prueba: <b>admin</b> / admin123 · '
                        '<b>cliente</b> / cliente123</div>', unsafe_allow_html=True)

        with t_new:
            with st.form("registro", clear_on_submit=False):
                nombre = st.text_input("Nombre completo")
                usuario = st.text_input("Usuario (sin espacios)", key="reg_usuario")
                c1, c2 = st.columns(2)
                clave = c1.text_input("Contraseña (mínimo 6 caracteres)", type="password", key="reg_clave")
                clave2 = c2.text_input("Repite la contraseña", type="password")
                crear = st.form_submit_button("Crear cuenta", type="primary", width="stretch")
            if crear:
                u = usuario.strip().lower()
                if not (nombre.strip() and u):
                    st.error("Completa tu nombre y el usuario.")
                elif " " in u:
                    st.error("El usuario no puede tener espacios.")
                elif len(clave) < 6:
                    st.error("La contraseña debe tener al menos 6 caracteres.")
                elif clave != clave2:
                    st.error("Las contraseñas no coinciden.")
                elif get_db().execute("SELECT 1 FROM usuarios WHERE usuario = ?", (u,)).fetchone():
                    st.error("Ese usuario ya existe. Elige otro.")
                else:
                    ejecutar("INSERT INTO usuarios(usuario, nombre, rol, clave) VALUES (?,?,?,?)",
                             (u, nombre.strip(), ROL_USUARIO, hash_clave(clave)))
                    st.success("Cuenta creada. Ya puedes ingresar desde la pestaña «Ingresar».")


def cerrar_sesion():
    for k in ("user", "aviso"):
        st.session_state.pop(k, None)
    st.rerun()


# =====================================================================
# Módulos
# =====================================================================
def mod_panel():
    st.title("Panel de control")
    d = consulta(BASE)
    ent = d[d.Estado == "Entregado"].copy()
    ent["Minutos"] = [minutos(a, b) for a, b in zip(ent.creado, ent.entregado)]
    a_tiempo = (ent.Minutos <= REF).mean() * 100 if len(ent) else None
    en_curso = int((d.Estado != "Entregado").sum())
    tono = "" if a_tiempo is None else ("ok" if a_tiempo >= 80 else "aviso" if a_tiempo >= 60 else "alerta")

    c = st.columns(5)
    c[0].markdown(kpi("Pedidos registrados", len(d)), unsafe_allow_html=True)
    c[1].markdown(kpi("Pedidos en curso", en_curso, "aviso"), unsafe_allow_html=True)
    c[2].markdown(kpi("Entregados a tiempo", f"{a_tiempo:.0f} %" if a_tiempo is not None else "—", tono),
                  unsafe_allow_html=True)
    c[3].markdown(kpi("Tiempo promedio", f"{ent.Minutos.mean():.0f} min" if len(ent) else "—"),
                  unsafe_allow_html=True)
    c[4].markdown(kpi("Calificación promedio",
                      f"{d.calificacion.mean():.1f} / 5" if d.calificacion.notna().any() else "—", "ok"),
                  unsafe_allow_html=True)
    st.write("")

    izq, der = st.columns(2)
    with izq.container(border=True):
        st.subheader("Pedidos por estado")
        st.bar_chart(d.Estado.value_counts().reindex(ESTADOS).fillna(0), color="#0E7490")
    with der.container(border=True):
        st.subheader("Tiempo promedio por zona (min)")
        st.bar_chart(ent.groupby("Zona").Minutos.mean().round(1), color="#F2A33A")

    st.subheader("Últimos pedidos")
    ult = d.sort_values("N°", ascending=False).head(8).copy()
    ult["Estado"] = ult.Estado.map(lambda e: f"{ICONO_ESTADO[e]} {e}")
    st.dataframe(ult[["N°", "Cliente", "Restaurante", "Zona", "Estado", "Repartidor", "Total (Bs)"]],
                 hide_index=True, width="stretch")


def mod_nuevo_pedido():
    user = st.session_state["user"]
    es_admin = user["rol"] == ROL_ADMIN
    st.title("Registrar nuevo pedido")
    rests = consulta("SELECT id, nombre FROM restaurantes")
    with st.form("nuevo", clear_on_submit=True):
        a, b = st.columns(2)
        if es_admin:
            cliente = a.text_input("Nombre del cliente")
        else:
            cliente = a.text_input("Cliente", value=user["nombre"], disabled=True)
        telefono = b.text_input("Teléfono")
        restaurante = a.selectbox("Restaurante", rests.nombre)
        zona = b.selectbox("Zona de entrega", ZONAS)
        direccion = a.text_input("Dirección")
        total = b.number_input("Total (Bs)", min_value=1.0, value=50.0, step=1.0)
        detalle = st.text_area("Detalle del pedido")
        enviar = st.form_submit_button("Registrar pedido", type="primary")
    if enviar:
        cliente = user["nombre"] if not es_admin else cliente
        if not (cliente and direccion and detalle):
            st.error("Completa el nombre del cliente, la dirección y el detalle del pedido.")
        else:
            rid = int(rests[rests.nombre == restaurante].id.iloc[0])
            rep = asignar_repartidor(zona)
            cur = ejecutar("""INSERT INTO pedidos(cliente, telefono, restaurante_id, detalle, total, zona,
                              direccion, estado, repartidor_id, creado, usuario_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                           (cliente, telefono, rid, detalle, total, zona, direccion, "Recibido",
                            rep[0], ahora().strftime(FMT), None if es_admin else user["id"]))
            aviso(f"Pedido N° {cur.lastrowid} registrado y asignado a {rep[1]}.")


def mod_mis_pedidos():
    user = st.session_state["user"]
    st.title("Mis pedidos")
    mis = consulta(BASE + " WHERE p.usuario_id = ? ORDER BY p.id DESC", (user["id"],))
    if mis.empty:
        st.info("Aún no tienes pedidos. Haz el primero en el módulo «Nuevo pedido».")
        return
    activos = mis[mis.Estado != "Entregado"]
    st.subheader(f"En curso ({len(activos)})")
    if activos.empty:
        st.caption("No tienes pedidos en camino ahora mismo.")
    for _, p in activos.iterrows():
        with st.container(border=True):
            m = minutos(p.creado)
            sit = situacion(m)
            st.markdown(f"**Pedido N° {p['N°']}** · {p.Restaurante} · Bs {p['Total (Bs)']:.0f}")
            st.markdown(ruta(p.Estado), unsafe_allow_html=True)
            st.caption(f"Hace {m} min (prometido: {REF} min) · {sit} · Repartidor: {p.Repartidor or 'por asignar'}")
    st.subheader("Historial")
    hist = mis[mis.Estado == "Entregado"].copy()
    if hist.empty:
        st.caption("Todavía no tienes pedidos entregados.")
    else:
        hist["Duración (min)"] = [minutos(a, b) for a, b in zip(hist.creado, hist.entregado)]
        hist["Mi calificación"] = hist.calificacion.map(lambda n: "★" * int(n) if pd.notna(n) else "Pendiente")
        st.dataframe(hist[["N°", "Restaurante", "Total (Bs)", "Duración (min)", "Mi calificación"]],
                     hide_index=True, width="stretch")


def mod_gestion():
    st.title("Gestión de pedidos")
    act = consulta(BASE + " WHERE p.estado != 'Entregado' ORDER BY p.id DESC")
    if act.empty:
        st.info("No hay pedidos en curso. Registra uno en el módulo «Nuevo pedido».")
        return
    vista = act[["N°", "Cliente", "Restaurante", "Zona", "Estado", "Repartidor", "Total (Bs)", "creado"]].copy()
    vista["Estado"] = vista.Estado.map(lambda e: f"{ICONO_ESTADO[e]} {e}")
    st.dataframe(vista.rename(columns={"creado": "Hora de registro"}), hide_index=True, width="stretch")
    with st.container(border=True):
        st.subheader("Actualizar estado")
        a, b = st.columns(2)
        pid = a.selectbox("Pedido", act["N°"])
        actual = act[act["N°"] == pid].Estado.iloc[0]
        nuevo = b.selectbox("Cambiar estado a", ESTADOS[ESTADOS.index(actual) + 1:])
        if st.button("Actualizar estado", type="primary"):
            entregado = ahora().strftime(FMT) if nuevo == "Entregado" else None
            ejecutar("UPDATE pedidos SET estado = ?, entregado = ? WHERE id = ?", (nuevo, entregado, int(pid)))
            aviso(f"Pedido N° {pid} actualizado a «{nuevo}».")


def mod_control():
    st.title("Control de entregas")
    st.caption("Control de lazo cerrado: mide, compara con la referencia y corrige.")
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
        return
    act["Minutos"] = [minutos(x) for x in act.creado]
    act["Situación"] = act.Minutos.apply(situacion)
    ret = act[act.Minutos > REF]
    c = st.columns(3)
    c[0].markdown(kpi("A tiempo", int((act.Minutos <= 20).sum()), "ok"), unsafe_allow_html=True)
    c[1].markdown(kpi("En riesgo", int(((act.Minutos > 20) & (act.Minutos <= REF)).sum()), "aviso"),
                  unsafe_allow_html=True)
    c[2].markdown(kpi("Retrasados", len(ret), "alerta"), unsafe_allow_html=True)
    st.write("")
    st.dataframe(act[["N°", "Cliente", "Zona", "Estado", "Repartidor", "Minutos", "Situación"]]
                 .sort_values("Minutos", ascending=False), hide_index=True, width="stretch")
    if ret.empty:
        st.success("Ningún pedido supera el tiempo prometido.")
        return
    with st.container(border=True):
        st.subheader("Acciones correctivas")
        pid = st.selectbox("Pedido retrasado", ret["N°"])
        fila = ret[ret["N°"] == pid].iloc[0]
        a, b = st.columns(2)
        if a.button("Reasignar repartidor", width="stretch"):
            actual = get_db().execute("SELECT repartidor_id FROM pedidos WHERE id = ?", (int(pid),)).fetchone()[0]
            rep = asignar_repartidor(fila.Zona, actual or 0)
            ejecutar("UPDATE pedidos SET repartidor_id = ? WHERE id = ?", (rep[0], int(pid)))
            aviso(f"Pedido N° {pid} reasignado a {rep[1]}.")
        if b.button("Notificar al cliente", width="stretch"):
            aviso(f"Se notificó a {fila.Cliente} sobre la demora del pedido N° {pid}.")


def mod_calificar():
    user = st.session_state["user"]
    st.title("Calificar pedido")
    st.caption("Tu calificación es la retroalimentación que permite mejorar el servicio.")
    pend = consulta(BASE + " WHERE p.estado = 'Entregado' AND p.calificacion IS NULL AND p.usuario_id = ?",
                    (user["id"],))
    if pend.empty:
        st.info("No tienes pedidos entregados pendientes de calificación.")
        return
    nombres = dict(zip(pend["N°"], pend.Restaurante))
    with st.container(border=True):
        pid = st.selectbox("Pedido entregado", pend["N°"], format_func=lambda x: f"N° {x} – {nombres[x]}")
        nota = st.slider("Calificación", 1, 5, 5)
        comentario = st.text_input("Comentario (opcional)")
        if st.button("Guardar calificación", type="primary"):
            ejecutar("UPDATE pedidos SET calificacion = ?, comentario = ? WHERE id = ? AND usuario_id = ?",
                     (nota, comentario, int(pid), user["id"]))
            aviso(f"Calificación del pedido N° {pid} guardada.")


def mod_calificaciones():
    st.title("Calificaciones")
    d = consulta(BASE + " WHERE p.calificacion IS NOT NULL ORDER BY p.id DESC")
    if d.empty:
        st.info("Todavía no hay calificaciones de clientes.")
        return
    c = st.columns(3)
    c[0].markdown(kpi("Calificaciones recibidas", len(d)), unsafe_allow_html=True)
    c[1].markdown(kpi("Promedio general", f"{d.calificacion.mean():.1f} / 5", "ok"), unsafe_allow_html=True)
    c[2].markdown(kpi("Notas de 1 a 3", int((d.calificacion <= 3).sum()), "alerta"), unsafe_allow_html=True)
    st.write("")
    with st.container(border=True):
        st.subheader("Promedio por restaurante")
        st.bar_chart(d.groupby("Restaurante").calificacion.mean().round(2), color="#F2A33A")
    d["Nota"] = d.calificacion.map(lambda n: "★" * int(n))
    st.dataframe(d[["N°", "Cliente", "Restaurante", "Repartidor", "Nota", "comentario"]]
                 .rename(columns={"comentario": "Comentario"}), hide_index=True, width="stretch")


def mod_usuarios():
    yo = st.session_state["user"]
    st.title("Usuarios")
    u = consulta("SELECT id, usuario AS Usuario, nombre AS Nombre, rol AS Rol FROM usuarios ORDER BY id")
    st.dataframe(u.drop(columns="id"), hide_index=True, width="stretch")

    izq, der = st.columns(2)
    with izq.container(border=True):
        st.subheader("Crear usuario")
        with st.form("crear_usuario", clear_on_submit=True):
            nombre = st.text_input("Nombre completo")
            usuario = st.text_input("Usuario (sin espacios)")
            clave = st.text_input("Contraseña inicial (mínimo 6)", type="password")
            rol = st.selectbox("Rol", [ROL_USUARIO, ROL_ADMIN])
            ok = st.form_submit_button("Crear usuario", type="primary")
        if ok:
            uu = usuario.strip().lower()
            if not (nombre.strip() and uu) or " " in uu or len(clave) < 6:
                st.error("Revisa los datos: nombre y usuario obligatorios, usuario sin espacios y contraseña de 6+ caracteres.")
            elif get_db().execute("SELECT 1 FROM usuarios WHERE usuario = ?", (uu,)).fetchone():
                st.error("Ese usuario ya existe.")
            else:
                ejecutar("INSERT INTO usuarios(usuario, nombre, rol, clave) VALUES (?,?,?,?)",
                         (uu, nombre.strip(), rol, hash_clave(clave)))
                aviso(f"Usuario «{uu}» creado.")

    with der.container(border=True):
        st.subheader("Editar usuario")
        sel = st.selectbox("Usuario", u.id, format_func=lambda i: f"{u[u.id == i].Usuario.iloc[0]} ({u[u.id == i].Rol.iloc[0]})")
        fila = u[u.id == sel].iloc[0]
        es_yo = int(sel) == yo["id"]
        rol_nuevo = st.selectbox("Rol", [ROL_USUARIO, ROL_ADMIN], index=[ROL_USUARIO, ROL_ADMIN].index(fila.Rol),
                                 disabled=es_yo, help="No puedes cambiar tu propio rol." if es_yo else None)
        clave_nueva = st.text_input("Nueva contraseña (opcional)", type="password", key="edit_clave")
        a, b = st.columns(2)
        if a.button("Guardar cambios", type="primary", width="stretch"):
            if clave_nueva and len(clave_nueva) < 6:
                st.error("La contraseña debe tener al menos 6 caracteres.")
            else:
                ejecutar("UPDATE usuarios SET rol = ? WHERE id = ?", (rol_nuevo, int(sel)))
                if clave_nueva:
                    ejecutar("UPDATE usuarios SET clave = ? WHERE id = ?", (hash_clave(clave_nueva), int(sel)))
                aviso(f"Usuario «{fila.Usuario}» actualizado.")
        if b.button("Eliminar usuario", width="stretch", disabled=es_yo,
                    help="No puedes eliminar tu propia cuenta." if es_yo else None):
            ejecutar("UPDATE pedidos SET usuario_id = NULL WHERE usuario_id = ?", (int(sel),))
            ejecutar("DELETE FROM usuarios WHERE id = ?", (int(sel),))
            aviso(f"Usuario «{fila.Usuario}» eliminado.")


def mod_cuenta():
    user = st.session_state["user"]
    st.title("Mi cuenta")
    rol_txt = "Administrador" if user["rol"] == ROL_ADMIN else "Usuario"
    st.markdown(f"**{user['nombre']}** · usuario `{user['usuario']}` · "
                f'<span class="insignia i-{user["rol"]}">{rol_txt}</span>', unsafe_allow_html=True)
    with st.container(border=True):
        st.subheader("Cambiar contraseña")
        with st.form("cambiar_clave", clear_on_submit=True):
            actual = st.text_input("Contraseña actual", type="password")
            nueva = st.text_input("Contraseña nueva (mínimo 6 caracteres)", type="password")
            nueva2 = st.text_input("Repite la contraseña nueva", type="password")
            ok = st.form_submit_button("Guardar contraseña", type="primary")
        if ok:
            guardada = get_db().execute("SELECT clave FROM usuarios WHERE id = ?", (user["id"],)).fetchone()[0]
            if not clave_correcta(actual, guardada):
                st.error("La contraseña actual no es correcta.")
            elif len(nueva) < 6:
                st.error("La contraseña nueva debe tener al menos 6 caracteres.")
            elif nueva != nueva2:
                st.error("Las contraseñas nuevas no coinciden.")
            else:
                ejecutar("UPDATE usuarios SET clave = ? WHERE id = ?", (hash_clave(nueva), user["id"]))
                aviso("Contraseña actualizada.")


PAGINAS = {
    "Panel de control": mod_panel, "Nuevo pedido": mod_nuevo_pedido, "Gestión de pedidos": mod_gestion,
    "Control de entregas": mod_control, "Calificaciones": mod_calificaciones, "Usuarios": mod_usuarios,
    "Mis pedidos": mod_mis_pedidos, "Calificar pedido": mod_calificar, "Mi cuenta": mod_cuenta,
}


# =====================================================================
# Aplicación
# =====================================================================
def main():
    if "user" not in st.session_state:
        pantalla_acceso()
        return

    user = st.session_state["user"]
    modulos = MODULOS[user["rol"]]
    rol_txt = "Administrador" if user["rol"] == ROL_ADMIN else "Usuario"

    with st.sidebar:
        st.markdown('<div class="marca">🛵 Entrega<span>Pedidos</span></div>', unsafe_allow_html=True)
        st.markdown(f'<div class="chip-usuario"><b>{user["nombre"]}</b>'
                    f'<span class="insignia i-{user["rol"]}">{rol_txt}</span></div>', unsafe_allow_html=True)
        pagina = st.radio("Módulo", list(modulos), format_func=lambda m: f"{modulos[m]}  {m}",
                          label_visibility="collapsed")
        st.caption(f"Tiempo de entrega prometido: {REF} minutos")
        st.divider()
        if user["rol"] == ROL_ADMIN:
            with st.expander("Herramientas de administrador"):
                if st.button("Reiniciar datos de demostración", width="stretch"):
                    db = get_db()
                    db.executescript("DELETE FROM pedidos; DELETE FROM repartidores; DELETE FROM restaurantes;")
                    datos_iniciales(db)
                    db.commit()
                    aviso("Datos de demostración reiniciados.")
        if st.button("Cerrar sesión", width="stretch"):
            cerrar_sesion()

    if "aviso" in st.session_state:
        st.success(st.session_state.pop("aviso"))

    # Control de acceso: solo se ejecuta un módulo permitido para el rol
    if pagina in modulos:
        PAGINAS[pagina]()
    else:
        st.error("No tienes permiso para ver este módulo.")


main()
