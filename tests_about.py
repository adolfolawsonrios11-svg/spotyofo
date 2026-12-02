"""Pruebas de «Acerca de», el buzón de sugerencias y la bandeja del administrador.

Uso (app corriendo con la base de PRUEBA y la cuenta demo creada):
  python tests_about.py http://127.0.0.1:5050
  python tests_about.py http://127.0.0.1:5050 --chrome "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe" [--shots DIR]

Crea directamente en la base las cuentas zzab_admin, zzab_user, zzab_other, zzab_rate y zzab_gone (no hace falta la clave del
administrador real) y filas «ZZAB …» en `suggestions`; al final borra todo. Con --chrome corre además about_e2e.mjs
(Chrome real: tema claro y oscuro, escritorio y móvil, XSS renderizado). Solo biblioteca estándar + los módulos del proyecto.
"""

import argparse
import http.cookiejar
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import config  # noqa: F401  (carga .env)

import accounts
import db

ap = argparse.ArgumentParser()
ap.add_argument("base")
ap.add_argument("--demo-user", default=os.environ.get("SPOTY_DEMO_USER", "demo"))
ap.add_argument("--chrome", default="")
ap.add_argument("--shots", default="")
args = ap.parse_args()
BASE = args.base.rstrip("/")
DEMO_PASS = os.environ.get("SPOTY_DEMO_PASSWORD", "")
PASS = "Clave-Acerca-2026!"
ROOT = Path(__file__).resolve().parent
ok = True
count = 0
XSS = '<script>window.__xss=1</script><img src=x onerror="window.__xss=2">"\'&'


def check(name, cond, info=""):
    global ok, count
    count += 1
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  -> {str(info)[:300]}"))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class AnyCookie(http.cookiejar.DefaultCookiePolicy):
    def return_ok_secure(self, cookie, request):
        return True


class Client:
    def __init__(self):
        self.jar = http.cookiejar.CookieJar(policy=AnyCookie())
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar), NoRedirect)
        self.csrf = ""

    def raw(self, method, path, data=None, headers=None):
        req = urllib.request.Request(BASE + path, method=method, data=data, headers=headers or {})
        try:
            with self.opener.open(req) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    def form(self, path, fields):
        st, h, body = self.raw("GET", path)
        m = re.search(r'name="csrf_token" value="([^"]+)"', body.decode("utf-8", "replace"))
        headers = {"Content-Type": "application/x-www-form-urlencoded", "Origin": BASE}
        data = urllib.parse.urlencode({"csrf_token": m.group(1) if m else "", **fields}).encode()
        st, h, body = self.raw("POST", path, data, headers)
        return st, h, body.decode("utf-8", "replace")

    def api(self, method, path, body=None, headers=None, data=None, csrf=True, xrw=True, with_headers=False):
        hdrs = {"Accept": "application/json"}
        if xrw:
            hdrs["X-Requested-With"] = "SpotyOFO"
        if csrf:
            hdrs["X-CSRF-Token"] = self.csrf
        if body is not None:
            hdrs["Content-Type"] = "application/json"
            data = json.dumps(body).encode()
        hdrs.update(headers or {})
        st, h, raw = self.raw(method, path, data, hdrs)
        try:
            parsed = json.loads(raw or b"{}")
        except ValueError:
            parsed = {"_raw": raw[:200]}
        return (st, parsed, h) if with_headers else (st, parsed)

    def login(self, user, password):
        st, h, text = self.form("/login", {"username": user, "password": password})
        if st in (302, 303):
            code, me = self.api("GET", "/api/me")
            if code == 200:
                self.csrf = me["csrf"]
        return st, text

    def demo(self):
        st, h, text = self.form("/login/demo", {})
        if st in (302, 303):
            code, me = self.api("GET", "/api/me")
            if code == 200:
                self.csrf = me["csrf"]
        return st


conn = db.connect()
db.init_schema(conn)
USERS = ("zzab_admin", "zzab_user", "zzab_other", "zzab_rate", "zzab_gone", "zzab_e2e")


def cleanup():
    with conn.cursor() as cur:
        cur.execute("DELETE FROM suggestions WHERE username LIKE 'zzab\\_%' OR subject LIKE 'ZZAB%' OR message LIKE 'ZZAB%'")
        cur.execute("SELECT id FROM users WHERE username LIKE 'zzab\\_%'")
        for row in cur.fetchall():
            cur.execute("DELETE FROM playlists WHERE owner_id = %s", (row["id"],))
            cur.execute("DELETE FROM play_history WHERE user_id = %s", (row["id"],))
            cur.execute("DELETE FROM users WHERE id = %s", (row["id"],))
        # lo que la demo envió (si el servidor lo hubiera permitido): nada debe quedar
        cur.execute("DELETE FROM suggestions WHERE message LIKE 'ZZAB%'")


def make_user(name, role="user"):
    return accounts.create_user(conn, name, name, PASS, role=role, status="active")


cleanup()
ids = {name: make_user(name, "admin" if name == "zzab_admin" else "user") for name in USERS}
admin, user, other, rate, demo_c, anon = Client(), Client(), Client(), Client(), Client(), Client()
for client, name in ((admin, "zzab_admin"), (user, "zzab_user"), (other, "zzab_other"), (rate, "zzab_rate")):
    st, _ = client.login(name, PASS)
    check(f"login {name}", st in (302, 303), st)
demo_ok = False
if DEMO_PASS:
    demo_ok = demo_c.demo() in (302, 303) or demo_c.login(args.demo_user, DEMO_PASS)[0] in (302, 303)
    check("login demo", demo_ok)
else:
    print("AVISO: falta SPOTY_DEMO_PASSWORD; se omiten las pruebas con la demo")

OK_MSG = "ZZAB mensaje de prueba valido"

# ---------- permisos ----------
st, d = anon.api("GET", "/api/suggestions/mine", csrf=False)
check("sin sesión: Mis sugerencias -> 401", st == 401, st)
st, d = anon.api("POST", "/api/suggestions", {"category": "otro", "message": OK_MSG}, csrf=False)
check("sin sesión: enviar -> 401", st == 401, st)
for method, path in (("GET", "/api/admin/suggestions"), ("GET", "/api/admin/suggestions/1"), ("PATCH", "/api/admin/suggestions/1"), ("DELETE", "/api/admin/suggestions/1")):
    st, d = anon.api(method, path, {"status": "leida"} if method == "PATCH" else None, csrf=False)
    check(f"sin sesión: {method} {path} -> 401", st == 401, st)
    st, d = user.api(method, path, {"status": "leida"} if method == "PATCH" else None)
    check(f"cuenta normal: {method} {path} -> 403", st == 403, (st, d))
    if demo_ok:
        st, d = demo_c.api(method, path, {"status": "leida"} if method == "PATCH" else None)
        check(f"demo: {method} {path} -> 403", st == 403, (st, d))
if demo_ok:
    st, d = demo_c.api("POST", "/api/suggestions", {"category": "otro", "message": "ZZAB la demo intenta enviar spam"})
    check("demo: no puede enviar (403, con aviso)", st == 403 and d.get("demo") is True and "demo" in d.get("error", "").lower(), (st, d))
    st, d = demo_c.api("GET", "/api/suggestions/mine")
    check("demo: Mis sugerencias vacío y marcado demo", st == 200 and d.get("items") == [] and d.get("demo") is True, (st, d))
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM suggestions WHERE message LIKE 'ZZAB la demo%'")
        check("demo: nada se guardó", cur.fetchone()["n"] == 0)
st, d = admin.api("GET", "/api/admin/suggestions")
check("administrador: bandeja 200 con contadores", st == 200 and "items" in d and "counts" in d and "new" in d, (st, d))
st, d = user.api("POST", "/api/suggestions", {"category": "otro", "message": OK_MSG}, csrf=False)
check("sin token CSRF -> 403", st == 403, (st, d))
st, d = user.api("POST", "/api/suggestions", {"category": "otro", "message": OK_MSG}, xrw=False)
check("sin cabecera X-Requested-With -> 403", st == 403, (st, d))
st, d = user.api("POST", "/api/suggestions", {"category": "otro", "message": OK_MSG}, headers={"Origin": "https://otro.example"})
check("Origin de otro sitio -> 403", st == 403, (st, d))
st, d = user.api("POST", "/api/suggestions", {"category": "otro", "message": OK_MSG}, headers={"X-CSRF-Token": "malo"})
check("token CSRF incorrecto -> 403", st == 403, (st, d))
st, d = admin.api("DELETE", "/api/admin/suggestions/1", csrf=False)
check("admin sin CSRF no borra (403)", st == 403, (st, d))
with conn.cursor() as cur:
    cur.execute("SELECT COUNT(*) AS n FROM suggestions WHERE username LIKE 'zzab\\_%'")
    check("ninguna petición rechazada guardó nada", cur.fetchone()["n"] == 0)
st, me_admin = admin.api("GET", "/api/me")
st2, me_user = user.api("GET", "/api/me")
check("/api/me: solo el administrador recibe suggestions_new", "suggestions_new" in me_admin and "suggestions_new" not in me_user, (me_admin.keys(), me_user.keys()))

# ---------- validación ----------
def send(client, **fields):
    return client.api("POST", "/api/suggestions", fields)


for bad, why in (({}, "sin nada"), ({"category": "xx", "message": OK_MSG}, "categoría inválida"), ({"message": OK_MSG}, "sin categoría"), ({"category": ["otro"], "message": OK_MSG}, "categoría lista")):
    st, d = send(user, **bad)
    check(f"validación: {why} -> 400", st == 400 and d.get("field") == "category", (st, d))
for text, why in (("", "vacío"), ("   \n\t  ", "solo espacios"), ("corto 9ch", "9 caracteres"), (None, "nulo"), (12345, "número"), (["a" * 20], "lista")):
    st, d = send(user, category="otro", message=text)
    check(f"validación: mensaje {why} -> 400 (field message)", st == 400 and d.get("field") == "message", (st, d))
st, d = user.api("POST", "/api/suggestions", data=b"no es json", headers={"Content-Type": "application/json"})
check("validación: cuerpo que no es JSON -> 400", st == 400, (st, d))
st, d = user.api("POST", "/api/suggestions", ["otro"])
check("validación: cuerpo lista -> 400", st == 400, (st, d))
st, d = send(user, category="otro", message="x" * 2001)
check("validación: 2001 caracteres -> 400", st == 400 and d.get("field") == "message", (st, d))
st, d = send(user, category="otro", subject="a" * 121, message=OK_MSG + " asunto largo")
check("validación: asunto de 121 -> 400 (field subject)", st == 400 and d.get("field") == "subject", (st, d))
with conn.cursor() as cur:
    cur.execute("SELECT COUNT(*) AS n FROM suggestions WHERE username LIKE 'zzab\\_%'")
    check("lo inválido no se guarda ni cuenta para el límite", cur.fetchone()["n"] == 0)
st, d = send(user, category="otro", message=("ZZAB " + "x" * 1995))
check("validación: exactamente 2000 caracteres -> 201", st == 201 and len(d["item"]["message"]) == 2000, (st, str(d)[:200]))
st, d = send(user, category="error", subject="ZZAB  asunto \n con \t espacios   y\x00 control", message="ZZAB diez  caracteres\x00 con\x07 control\nsegunda línea")
item = d.get("item", {})
check("mensaje válido -> 201, categoría y estado nueva", st == 201 and item.get("category") == "error" and item.get("status") == "nueva" and item.get("category_label") == "Error", (st, d))
check("asunto en una línea y sin caracteres de control", item.get("subject") == "ZZAB asunto con espacios y control", item.get("subject"))
check("mensaje sin caracteres de control y conserva el salto de línea", "\x00" not in item.get("message", "") and "\x07" not in item.get("message", "") and "\n" in item.get("message", ""), repr(item.get("message")))
check("fecha en hora de Chile con formato dd-mm-aaaa hh:mm", re.fullmatch(r"\d\d-\d\d-\d{4} \d\d:\d\d", item.get("created_label", "")) is not None, item.get("created_label"))
st, d = send(user, category="error", subject="otro", message="ZZAB diez  caracteres\x00 con\x07 control\nsegunda línea")
check("el mismo mensaje enviado de nuevo -> 409 (duplicado)", st == 409 and d.get("field") == "message", (st, d))
for cat in ("sugerencia", "cancion", "otro"):
    st, d = send(other, category=cat, message=f"ZZAB categoría {cat} correcta")
    check(f"categoría {cat} aceptada", st == 201 and d["item"]["category"] == cat, (st, d))
st, d = send(other, category="  SUGERENCIA ", message="ZZAB mayúsculas y espacios en la categoría")
check("la categoría se normaliza (mayúsculas y espacios)", st == 201 and d["item"]["category"] == "sugerencia", (st, d))
with conn.cursor() as cur:
    cur.execute("SELECT user_agent, app_version, username FROM suggestions WHERE id = %s", (item["id"],))
    row = cur.fetchone()
check("se guarda el usuario, la versión de la app y el dispositivo", row and row["username"] == "zzab_user" and row["app_version"] and "Python-urllib" in row["user_agent"], row)

# ---------- límite de uso ----------
st, d = send(rate, category="otro", message="x")
check("límite: un intento inválido no gasta cupo", st == 400)
codes = []
for i in range(5):
    st, d = send(rate, category="otro", message=f"ZZAB mensaje de límite número {i}")
    codes.append(st)
check("límite: 5 mensajes por hora salen 201", codes == [201] * 5, codes)
st, d = send(rate, category="otro", message="ZZAB mensaje de límite número 6")
check("límite: el sexto -> 429 con mensaje claro", st == 429 and "hora" in d.get("error", ""), (st, d))
st, d = send(other, category="otro", message="ZZAB otra cuenta sigue pudiendo enviar")
check("límite: es por usuario (otra cuenta sigue enviando)", st == 201, (st, d))
with conn.cursor() as cur:
    cur.execute("SELECT COUNT(*) AS n FROM suggestions WHERE username = 'zzab_rate'")
    check("límite: solo quedaron guardados 5", cur.fetchone()["n"] == 5)

# ---------- XSS ----------
st, d = send(user, category="otro", subject="ZZAB " + XSS, message="ZZAB " + XSS)
xid = d.get("item", {}).get("id")
check("XSS: el servidor acepta el texto y lo guarda tal cual (se escapa al mostrar)", st == 201 and d["item"]["message"] == "ZZAB " + XSS, (st, d))
st, d, h = admin.api("GET", f"/api/admin/suggestions/{xid}", with_headers=True)
check("XSS: la API lo entrega como JSON (nunca HTML) con nosniff", h.get("Content-Type", "").startswith("application/json") and h.get("X-Content-Type-Options") == "nosniff" and d["item"]["subject"] == "ZZAB " + XSS, h)
st, d = user.api("GET", "/api/suggestions/mine")
check("XSS: Mis sugerencias lo devuelve igual (JSON)", any(i["id"] == xid and i["message"] == "ZZAB " + XSS for i in d.get("items", [])))
src = (ROOT / "static/js/about.js").read_text(encoding="utf-8")


def template_exprs(code):
    """Expresiones ${...} de las plantillas, con las llaves bien balanceadas."""
    out, i = [], 0
    while True:
        i = code.find("${", i)
        if i < 0:
            return out
        depth, j = 1, i + 2
        while j < len(code) and depth:
            depth += {"{": 1, "}": -1}.get(code[j], 0)
            j += 1
        out.append(code[i + 2 : j - 1])
        i = j


def without_esc(expr):
    """Quita las llamadas esc(...) (con paréntesis balanceados)."""
    while True:
        i = expr.find("esc(")
        if i < 0:
            return expr
        depth, j = 1, i + 4
        while j < len(expr) and depth:
            depth += {"(": 1, ")": -1}.get(expr[j], 0)
            j += 1
        expr = expr[:i] + expr[j:]


TEXT_FIELDS = r"(subject|message|username|display_name|admin_note|user_agent|app_version|category_label|status_label|created_label|status_changed_label|created_at|status_changed_at)"
bad = []
for expr in template_exprs(src):
    rest = without_esc(expr)
    if "?" in rest:  # la condición de un ternario no se imprime
        rest = rest.split("?", 1)[1]
    if re.search(r"\b(item|data|result|error|row)\." + TEXT_FIELDS + r"\b", rest) and not re.search(r"===|!==", rest):
        bad.append(expr.strip())
check("XSS: about.js escapa con esc() todo dato escrito por personas", not bad, bad)
check("XSS: about.js no usa eval, document.write ni atributos on*=", not re.search(r"\beval\(|document\.write|\son[a-z]+=\"?\$", src))
check("XSS: el texto de error del formulario va con textContent", "out.textContent = message" in src)
st, h, body = anon.raw("GET", "/login")
csp = h.get("Content-Security-Policy", "")
check("CSP: script-src 'self' sin unsafe-inline", "script-src 'self'" in csp and "script-src 'self' 'unsafe-inline'" not in csp, csp)
html = (ROOT / "templates/index.html").read_text(encoding="utf-8")
check("index.html sin scripts en línea ni manejadores on*", not re.search(r"<script(?![^>]*\ssrc=)", html) and not re.search(r"\son(click|load|error)=", html))

# ---------- Mis sugerencias: solo las propias y sin nota interna ----------
st, mine = user.api("GET", "/api/suggestions/mine")
mine_ids = {i["id"] for i in mine["items"]}
st, theirs = other.api("GET", "/api/suggestions/mine")
check("Mis sugerencias: cada cuenta ve solo las suyas", item["id"] in mine_ids and not (mine_ids & {i["id"] for i in theirs["items"]}) and all("ZZAB" in i["message"] for i in mine["items"]), (mine_ids, theirs))
check("Mis sugerencias: sin nota interna, usuario ni datos técnicos", all(not ({"admin_note", "username", "user_agent", "app_version", "user_id"} & set(i)) for i in mine["items"]), mine["items"][0].keys())
st, d = user.api("GET", f"/api/admin/suggestions/{item['id']}")
check("una cuenta no puede abrir el detalle (403)", st == 403)

# ---------- estados, notas y contadores ----------
st, d = admin.api("GET", "/api/admin/suggestions?status=nueva")
new_before = d["new"]
st, me_a = admin.api("GET", "/api/me")
check("contador de nuevas coincide en /api/admin/suggestions y /api/me", new_before == me_a["suggestions_new"] and new_before >= 1, (new_before, me_a.get("suggestions_new")))
sid = item["id"]
st, d = admin.api("GET", f"/api/admin/suggestions/{sid}")
a = d["item"]
check("detalle: usuario, versión, dispositivo, fecha y estado nueva", st == 200 and a["username"] == "zzab_user" and a["status"] == "nueva" and a["app_version"] and a["user_agent"] and a["created_at"].endswith("Z") and a["status_changed_at"] == "", (st, a))
st, d = admin.api("PATCH", f"/api/admin/suggestions/{sid}", {"status": "leida"})
check("estado -> leída (200), fecha de cambio registrada y contador baja", st == 200 and d["item"]["status"] == "leida" and d["item"]["status_changed_label"] and d["new"] == new_before - 1, (st, d))
first_change = d["item"]["status_changed_at"]
for status in ("en_curso", "resuelta", "descartada", "nueva", "leida"):
    st, d = admin.api("PATCH", f"/api/admin/suggestions/{sid}", {"status": status})
    check(f"estado -> {status} (200)", st == 200 and d["item"]["status"] == status and d["item"]["status_label"] == {"en_curso": "En curso", "resuelta": "Resuelta", "descartada": "Descartada", "nueva": "Nueva", "leida": "Leída"}[status], (st, d))
st, d = admin.api("PATCH", f"/api/admin/suggestions/{sid}", {"status": "borrada"})
check("estado inválido -> 400", st == 400 and d.get("field") == "status", (st, d))
st, d = admin.api("PATCH", f"/api/admin/suggestions/{sid}", {"status": ["leida"]})
check("estado con tipo inválido -> 400", st == 400, (st, d))
st, d = admin.api("PATCH", f"/api/admin/suggestions/{sid}", {})
check("PATCH vacío -> 400", st == 400, (st, d))
st, d = admin.api("PATCH", f"/api/admin/suggestions/{sid}", {"admin_note": "n" * 1001})
check("nota de 1001 caracteres -> 400", st == 400 and d.get("field") == "admin_note", (st, d))
st, d = admin.api("PATCH", f"/api/admin/suggestions/{sid}", {"admin_note": "Lo vamos a incluir <b>pronto</b>"})
check("nota interna guardada (se escapa al mostrar)", st == 200 and d["item"]["admin_note"] == "Lo vamos a incluir <b>pronto</b>" and d["item"]["status"] == "leida", (st, d))
with conn.cursor() as cur:
    cur.execute("SELECT status_changed_at, status_changed_by FROM suggestions WHERE id = %s", (sid,))
    r1 = cur.fetchone()
st, d = admin.api("PATCH", f"/api/admin/suggestions/{sid}", {"status": "leida", "admin_note": "Lo vamos a incluir <b>pronto</b>"})
with conn.cursor() as cur:
    cur.execute("SELECT status_changed_at FROM suggestions WHERE id = %s", (sid,))
    r2 = cur.fetchone()
check("guardar el mismo estado no cambia la fecha de cambio de estado", r1["status_changed_at"] == r2["status_changed_at"] and r1["status_changed_by"] == ids["zzab_admin"], (r1, r2))
st, d = admin.api("PATCH", "/api/admin/suggestions/99999999", {"status": "leida"})
check("PATCH de una sugerencia que no existe -> 404", st == 404, (st, d))
st, d = admin.api("GET", "/api/admin/suggestions/99999999")
check("detalle de una que no existe -> 404", st == 404, (st, d))
st, d = admin.api("DELETE", "/api/admin/suggestions/99999999")
check("borrar una que no existe -> 404", st == 404, (st, d))
st, mine = user.api("GET", "/api/suggestions/mine")
mine_item = [i for i in mine["items"] if i["id"] == sid][0]
check("el usuario ve el nuevo estado pero no la nota del administrador", mine_item["status"] == "leida" and mine_item["status_label"] == "Leída" and "admin_note" not in mine_item and "pronto" not in json.dumps(mine), mine_item)
st, d = other.api("PATCH", f"/api/admin/suggestions/{sid}", {"status": "resuelta"})
check("otra cuenta no puede cambiar estados (403)", st == 403)

# ---------- listado: filtros, búsqueda, páginas y hora de Chile ----------
with conn.cursor() as cur:
    rows = [
        ("cancion", "ZZAB 100% real", "ZZAB pedido con guion_bajo y 100% literal", "nueva", "2026-12-01 23:30:00"),
        ("sugerencia", "ZZAB invierno", "ZZAB mensaje de invierno en hora de Chile", "resuelta", "2026-07-01 12:00:00"),
        ("otro", "ZZAB sin coincidencia 100x real", "ZZAB la búsqueda con porcentaje no debe tratar % como comodín", "leida", "2026-06-01 10:00:00"),
    ]
    for category, subject, message, status, created in rows:
        cur.execute(
            "INSERT INTO suggestions (user_id, username, display_name, category, subject, message, status, created_at) "
            "VALUES (%s, 'zzab_user', 'zzab_user', %s, %s, %s, %s, %s)",
            (ids["zzab_user"], category, subject, message, status, created),
        )
    for n in range(30):
        cur.execute(
            "INSERT INTO suggestions (user_id, username, display_name, category, subject, message, status, created_at) VALUES (%s, 'zzab_gone', 'zzab_gone', 'otro', %s, 'ZZAB relleno para paginar', 'descartada', DATE_SUB('2026-05-01 00:00:00', INTERVAL %s MINUTE))",
            (ids["zzab_gone"], f"ZZAB relleno {n:02d}", n),
        )
st, d = admin.api("GET", "/api/admin/suggestions?q=ZZAB+100%25")
subjects = [i["subject"] for i in d["items"]]
check("búsqueda: «100%» se toma literal (no es comodín)", subjects == ["ZZAB 100% real"], subjects)
row = d["items"][0]
check("hora de Chile en verano (UTC-3): 23:30 UTC -> 20:30", row["created_label"] == "01-12-2026 20:30" and row["created_at"] == "2026-12-01T23:30:00Z", row)
st, d = admin.api("GET", "/api/admin/suggestions?q=invierno")
check("hora de Chile en invierno (UTC-4): 12:00 UTC -> 08:00", d["items"] and d["items"][0]["created_label"] == "01-07-2026 08:00", d["items"][:1])
st, d = admin.api("GET", "/api/admin/suggestions?q=guion_bajo")
check("búsqueda: «_» se toma literal y busca en el mensaje", [i["subject"] for i in d["items"]] == ["ZZAB 100% real"], d["items"])
st, d = admin.api("GET", "/api/admin/suggestions?q=zzab_user")
check("búsqueda por nombre de usuario", d["total"] >= 4 and all(i["username"] == "zzab_user" for i in d["items"]), d["total"])
st, d = admin.api("GET", "/api/admin/suggestions?status=resuelta&q=ZZAB")
check("filtro por estado", d["items"] and all(i["status"] == "resuelta" for i in d["items"]), d["items"][:1])
st, d = admin.api("GET", "/api/admin/suggestions?category=cancion&q=ZZAB")
check("filtro por categoría", d["items"] and all(i["category"] == "cancion" for i in d["items"]), d["items"][:1])
st, d = admin.api("GET", "/api/admin/suggestions?category=cancion&status=nueva&q=ZZAB+100")
check("filtros combinados", [i["subject"] for i in d["items"]] == ["ZZAB 100% real"], d["items"])
st, d = admin.api("GET", "/api/admin/suggestions?status=raro")
check("filtro de estado inválido -> 400", st == 400, (st, d))
st, d = admin.api("GET", "/api/admin/suggestions?category=raro")
check("filtro de categoría inválido -> 400", st == 400, (st, d))
st, d = admin.api("GET", "/api/admin/suggestions?q=" + urllib.parse.quote("<script>"))
check("búsqueda con HTML no rompe y no coincide", st == 200 and isinstance(d["items"], list), (st, d))
st, p1 = admin.api("GET", "/api/admin/suggestions?q=ZZAB+relleno&page=1")
st, p2 = admin.api("GET", "/api/admin/suggestions?q=ZZAB+relleno&page=2")
st, p9 = admin.api("GET", "/api/admin/suggestions?q=ZZAB+relleno&page=abc")
check("paginación: 30 filas = 25 + 5, total y páginas", p1["total"] == 30 and len(p1["items"]) == 25 and len(p2["items"]) == 5 and p1["pages"] == 2 and p1["page_size"] == 25, (p1["total"], len(p1["items"]), len(p2["items"])))
check("paginación: sin repetidos, orden por fecha descendente y página inválida = 1", not ({i["id"] for i in p1["items"]} & {i["id"] for i in p2["items"]}) and [i["created_at"] for i in p1["items"]] == sorted((i["created_at"] for i in p1["items"]), reverse=True) and p9["page"] == 1, p9["page"])
st, d = admin.api("GET", "/api/admin/suggestions?q=ZZAB")
check("el listado incluye usuario, categoría, asunto, estado y fecha", d["items"] and all({"username", "display_name", "category_label", "subject", "status_label", "created_label", "message"} <= set(i) for i in d["items"]))
check("contadores por estado suman el total", sum(d["counts"][k] for k in ("nueva", "leida", "en_curso", "resuelta", "descartada")) == d["counts"]["total"], d["counts"])

# ---------- borrar, y cuenta eliminada ----------
st, d = admin.api("DELETE", f"/api/admin/suggestions/{xid}")
check("el administrador borra una sugerencia", st == 200 and d.get("ok") is True and "new" in d, (st, d))
st, d = admin.api("GET", f"/api/admin/suggestions/{xid}")
check("borrada: ya no existe (404)", st == 404, (st, d))
st, mine = user.api("GET", "/api/suggestions/mine")
check("borrada: desaparece de Mis sugerencias", all(i["id"] != xid for i in mine["items"]))
st, d = user.api("DELETE", f"/api/admin/suggestions/{sid}")
check("una cuenta no puede borrar (403)", st == 403)
st, d = admin.api("DELETE", f"/api/admin/users/{ids['zzab_gone']}")
check("el administrador borra la cuenta zzab_gone", st == 200, (st, d))
st, d = admin.api("GET", "/api/admin/suggestions?q=ZZAB+relleno+00")
check("al borrar la cuenta, sus mensajes se conservan con el nombre y marcados «cuenta eliminada»", d["items"] and d["items"][0]["user_deleted"] is True and d["items"][0]["username"] == "zzab_gone", d["items"][:1])

# ---------- migración ----------
with conn.cursor() as cur:
    cur.execute("SELECT COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'suggestions'")
    cols = {r["COLUMN_NAME"]: r for r in cur.fetchall()}
    cur.execute("SELECT REFERENCED_TABLE_NAME, DELETE_RULE FROM information_schema.REFERENTIAL_CONSTRAINTS WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = 'suggestions'")
    fks = cur.fetchall()
want = {"id", "user_id", "username", "display_name", "category", "subject", "message", "status", "admin_note", "created_at", "status_changed_at", "status_changed_by", "app_version", "user_agent"}
check("migración: la tabla suggestions tiene todas las columnas", want <= set(cols), set(cols) ^ want)
check("migración: estados y categorías del enunciado", "'nueva','leida','en_curso','resuelta','descartada'" in cols["status"]["COLUMN_TYPE"] and "'sugerencia','error','cancion','otro'" in cols["category"]["COLUMN_TYPE"], (cols["status"]["COLUMN_TYPE"], cols["category"]["COLUMN_TYPE"]))
check("migración: el usuario es opcional y se conserva al borrar la cuenta (SET NULL)", cols["user_id"]["IS_NULLABLE"] == "YES" and any(f["REFERENCED_TABLE_NAME"] == "users" and f["DELETE_RULE"] == "SET NULL" for f in fks), fks)
schema = db.SCHEMA
stmt = [s.strip() for s in schema.split(";") if "CREATE TABLE IF NOT EXISTS suggestions" in s]
check("migración idempotente: CREATE TABLE IF NOT EXISTS", len(stmt) == 1)
try:
    with conn.cursor() as cur:
        cur.execute(stmt[0])
        cur.execute(stmt[0])
    db.init_schema(conn)
    db.init_schema(conn)
    again = True
except Exception as exc:  # noqa: BLE001
    again = str(exc)
check("migración idempotente: se puede ejecutar varias veces sin error", again is True, again)

# ---------- interfaz (estático) ----------
ui = (ROOT / "static/js/ui.js").read_text(encoding="utf-8")
apijs = (ROOT / "static/js/api.js").read_text(encoding="utf-8")
css = (ROOT / "static/css/app.css").read_text(encoding="utf-8")
mainjs = (ROOT / "static/js/main.js").read_text(encoding="utf-8")
check("menú: «Acerca de…» para todos (también la demo) y «Sugerencias» solo admin", 'href="#/about" id="user-about">Acerca de…' in html and 'id="user-suggestions" data-admin-only hidden' in html and 'id="user-about" data-admin-only' not in html)
check("menú: contador de sugerencias nuevas", 'id="user-suggestions-count"' in html and "paintNewSuggestions" in ui and "suggestions_new" in ui)
check("rutas: #/about y #/suggestions (solo admin; el resto vuelve al inicio)", 'name === "about"' in ui and 'name === "suggestions"' in ui and "if (!isAdmin()) return show(renderHome)" in ui)
check("about.js: autor, año y «Software libre y gratuito» sin licencia formal", "Adolfo Lawson Ríos" in src and "Software libre y gratuito" in src and not re.search(r"\b(GPL|MIT|Apache|licencia)\b", src, re.I) and "@" not in src.split("AUTHOR")[1][:60])
check("about.js: formulario con categoría, asunto opcional y mensaje de 10 a 2000", all(k in src for k in ("MESSAGE_MIN = 10", "MESSAGE_MAX = 2000", 'name="category"', 'name="subject"', 'name="message"', "Pedido de canción")))
check("about.js: la demo ve un aviso y no el formulario", "demoNotice()" in src and "isDemo() ? demoNotice() : formHtml()" in src)
check("api.js: endpoints de sugerencias", all(k in apijs for k in ("sendSuggestion", "mySuggestions", "adminSuggestions", "updateSuggestion", "deleteSuggestion")))
check("css: estilos de Acerca de, formulario, bandeja y estados (claro y oscuro con variables)", all(k in css for k in (".about-hero", ".sug-form", ".sug-table", ".sug-pill.is-en_curso", ".about-chip.is-free")))
check("assets: versión nueva 20261201b en main.js y ui.js; ui.js importa about.js", "?v=20261201b" in mainjs and "./about.js?v=20261201b" in ui)
st, h, body = anon.raw("GET", "/static/js/about.js?v=20261201b")
check("about.js se sirve sin sesión (como el resto de /static/js/)", st == 200 and b"createAbout" in body, st)

# ---------- Chrome real (opcional) ----------
if args.chrome:
    env = dict(os.environ, ABOUT_ADMIN="zzab_admin", ABOUT_USER="zzab_e2e", ABOUT_PASS=PASS, ABOUT_DEMO="1" if demo_ok else "")
    shots = args.shots or str(ROOT / "shots_acerca")
    done = subprocess.run(["node", str(ROOT / "about_e2e.mjs"), args.chrome, shots, BASE], capture_output=True, text=True, env=env, encoding="utf-8", errors="replace")
    out = done.stdout + done.stderr
    for line in out.splitlines():
        if line.startswith(("PASS", "FAIL")):
            count += 1
            ok &= line.startswith("PASS")
            print("e2e " + line)
        elif line.startswith("SHOT"):
            print(line)
    check("e2e terminó sin caerse", done.returncode == 0 and "TODO OK" in out, out[-600:])

cleanup()
with conn.cursor() as cur:
    cur.execute("SELECT COUNT(*) AS n FROM users WHERE username LIKE 'zzab\\_%'")
    left_users = cur.fetchone()["n"]
    cur.execute("SELECT COUNT(*) AS n FROM suggestions WHERE username LIKE 'zzab\\_%' OR message LIKE 'ZZAB%' OR subject LIKE 'ZZAB%'")
    left_rows = cur.fetchone()["n"]
check("limpieza: sin cuentas ni sugerencias de prueba", left_users == 0 and left_rows == 0, (left_users, left_rows))
print(f"\n{count} pruebas, {'todas OK' if ok else 'HAY FALLOS'}")
sys.exit(0 if ok else 1)
