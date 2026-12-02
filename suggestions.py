"""Acerca de y sugerencias: buzón de mensajes de los usuarios hacia el administrador.

Cada cuenta (menos la demo) puede enviar sugerencias, avisos de error o pedidos de canciones y ve el estado de las
suyas. Solo el administrador ve todas, con fecha, usuario y demás datos, y puede cambiar su estado, anotar y borrar.
El servidor valida todo (categoría, largo, caracteres de control); el texto se guarda tal cual lo escribió la persona
y SIEMPRE se escapa al mostrarlo en la interfaz (nunca se inserta como HTML).
Las horas se guardan en UTC y se entregan en hora de Chile.
"""

import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

CATEGORIES = {
    "sugerencia": "Sugerencia",
    "error": "Error",
    "cancion": "Pedido de canción",
    "otro": "Otro",
}
STATUSES = {
    "nueva": "Nueva",
    "leida": "Leída",
    "en_curso": "En curso",
    "resuelta": "Resuelta",
    "descartada": "Descartada",
}
SUBJECT_MAX = 120
MESSAGE_MIN = 10
MESSAGE_MAX = 2000
NOTE_MAX = 1000
SEARCH_MAX = 80
PAGE_SIZE = 25
MINE_LIMIT = 50
PER_WINDOW = 5  # sugerencias por usuario y ventana
WINDOW = 3600  # una hora
DUPLICATE_WINDOW_MIN = 60  # mismo texto del mismo usuario

# Caracteres de control salvo salto de línea y tabulación.
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
try:
    CHILE = ZoneInfo("America/Santiago")
except ZoneInfoNotFoundError:  # sin tzdata: se muestra en UTC (el sufijo lo deja claro)
    CHILE = None


class SuggestionError(Exception):
    def __init__(self, message, code=400, field=None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.field = field


def fmt_cl(value):
    """Fecha UTC (naive, como la devuelve la base) -> «01-12-2026 20:30» en hora de Chile."""
    if not isinstance(value, datetime):
        return ""
    stamp = value.replace(tzinfo=timezone.utc)
    if CHILE is not None:
        stamp = stamp.astimezone(CHILE)
    return stamp.strftime("%d-%m-%Y %H:%M") + ("" if CHILE is not None else " UTC")


def iso_utc(value):
    return value.replace(tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if isinstance(value, datetime) else ""


def clean_text(raw, limit):
    text = str(raw if raw is not None else "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = CONTROL_RE.sub("", text)
    return text.strip()[: limit * 4]  # corte de seguridad antes de medir (el largo exacto se valida aparte)


def clean_category(raw):
    value = raw.strip().lower() if isinstance(raw, str) else ""
    if value not in CATEGORIES:
        raise SuggestionError("Elige una categoría: Sugerencia, Error, Pedido de canción u Otro.", field="category")
    return value


def clean_subject(raw):
    if raw is not None and not isinstance(raw, str):
        raise SuggestionError("El asunto no es válido.", field="subject")
    text = " ".join(clean_text(raw, SUBJECT_MAX).split())  # una sola línea, espacios simples
    if len(text) > SUBJECT_MAX:
        raise SuggestionError(f"El asunto admite hasta {SUBJECT_MAX} caracteres.", field="subject")
    return text


def clean_message(raw):
    text = clean_text(raw, MESSAGE_MAX) if isinstance(raw, str) else ""
    if len(text) < MESSAGE_MIN:
        raise SuggestionError(f"Cuéntanos un poco más: el mensaje necesita al menos {MESSAGE_MIN} caracteres.", field="message")
    if len(text) > MESSAGE_MAX:
        raise SuggestionError(f"El mensaje admite hasta {MESSAGE_MAX} caracteres.", field="message")
    return text


def clean_status(raw):
    value = raw.strip().lower() if isinstance(raw, str) else ""
    if value not in STATUSES:
        raise SuggestionError("Estado no válido.", field="status")
    return value


def clean_note(raw):
    if raw is not None and not isinstance(raw, str):
        raise SuggestionError("La nota no es válida.", field="admin_note")
    text = clean_text(raw, NOTE_MAX)
    if len(text) > NOTE_MAX:
        raise SuggestionError(f"La nota admite hasta {NOTE_MAX} caracteres.", field="admin_note")
    return text


def clean_id(value):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise SuggestionError("Sugerencia no válida.", 404) from None
    if number < 1 or number > 2**31 - 1:
        raise SuggestionError("Sugerencia no válida.", 404)
    return number


def _like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def public_row(row, admin=False):
    """Lo que ve cada quien. La nota del administrador y los datos técnicos son solo para el administrador."""
    data = {
        "id": row["id"],
        "category": row["category"],
        "category_label": CATEGORIES.get(row["category"], row["category"]),
        "subject": row["subject"],
        "message": row["message"],
        "status": row["status"],
        "status_label": STATUSES.get(row["status"], row["status"]),
        "created_at": iso_utc(row["created_at"]),
        "created_label": fmt_cl(row["created_at"]),
    }
    if admin:
        data.update(
            user_id=row["user_id"],
            username=row["username"],
            display_name=row["display_name"] or row["username"],
            user_deleted=row["user_id"] is None,
            admin_note=row["admin_note"] or "",
            status_changed_at=iso_utc(row["status_changed_at"]),
            status_changed_label=fmt_cl(row["status_changed_at"]),
            app_version=row["app_version"] or "",
            user_agent=row["user_agent"] or "",
        )
    return data


def create(conn, user, category, subject, message, app_version="", user_agent=""):
    category = clean_category(category)
    subject = clean_subject(subject)
    message = clean_message(message)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id FROM suggestions
            WHERE user_id = %s AND message = %s AND created_at > DATE_SUB(UTC_TIMESTAMP(), INTERVAL %s MINUTE)
            LIMIT 1
            """,
            (user["id"], message, DUPLICATE_WINDOW_MIN),
        )
        if cur.fetchone():
            raise SuggestionError("Ya enviaste este mismo mensaje hace poco. Gracias, lo vamos a revisar.", 409, field="message")
        cur.execute(
            """
            INSERT INTO suggestions (user_id, username, display_name, category, subject, message, status,
                                     created_at, app_version, user_agent)
            VALUES (%s, %s, %s, %s, %s, %s, 'nueva', UTC_TIMESTAMP(), %s, %s)
            """,
            (
                user["id"], user["username"], (user.get("display_name") or user["username"])[:60], category, subject, message,
                str(app_version or "")[:32], " ".join(str(user_agent or "").split())[:255],
            ),
        )
        new_id = cur.lastrowid
        cur.execute("SELECT * FROM suggestions WHERE id = %s", (new_id,))
        return cur.fetchone()


def mine(conn, user_id):
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM suggestions WHERE user_id = %s ORDER BY created_at DESC, id DESC LIMIT %s",
            (user_id, MINE_LIMIT),
        )
        return [public_row(row) for row in cur.fetchall()]


def new_count(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM suggestions WHERE status = 'nueva'")
        return int(cur.fetchone()["n"])


def counts(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT status, COUNT(*) AS n FROM suggestions GROUP BY status")
        by_status = {row["status"]: int(row["n"]) for row in cur.fetchall()}
    return {key: by_status.get(key, 0) for key in STATUSES} | {"total": sum(by_status.values())}


def admin_list(conn, status="", category="", query="", page=1):
    where, params = [], []
    if status:
        where.append("status = %s")
        params.append(clean_status(status))
    if category:
        where.append("category = %s")
        params.append(clean_category(category))
    query = " ".join(clean_text(query, SEARCH_MAX).split())[:SEARCH_MAX]
    if query:
        like = f"%{_like(query)}%"
        where.append("(subject LIKE %s OR message LIKE %s OR username LIKE %s OR display_name LIKE %s)")
        params += [like, like, like, like]
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    try:
        page = max(1, min(int(page), 10_000))
    except (TypeError, ValueError):
        page = 1
    with conn.cursor() as cur:
        cur.execute(f"SELECT COUNT(*) AS n FROM suggestions{clause}", params)
        total = int(cur.fetchone()["n"])
        cur.execute(
            f"SELECT * FROM suggestions{clause} ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
            (*params, PAGE_SIZE, (page - 1) * PAGE_SIZE),
        )
        items = [public_row(row, admin=True) for row in cur.fetchall()]
    return {"items": items, "total": total, "page": page, "page_size": PAGE_SIZE, "pages": max(1, -(-total // PAGE_SIZE))}


def admin_get(conn, suggestion_id):
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM suggestions WHERE id = %s", (clean_id(suggestion_id),))
        row = cur.fetchone()
    if not row:
        raise SuggestionError("No encontré esa sugerencia.", 404)
    return public_row(row, admin=True)


def admin_update(conn, admin_id, suggestion_id, changes):
    suggestion_id = clean_id(suggestion_id)
    if not isinstance(changes, dict) or not ({"status", "admin_note"} & set(changes)):
        raise SuggestionError("No hay nada que cambiar.")
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM suggestions WHERE id = %s", (suggestion_id,))
        row = cur.fetchone()
        if not row:
            raise SuggestionError("No encontré esa sugerencia.", 404)
        sets, params = [], []
        if "status" in changes:
            status = clean_status(changes["status"])
            if status != row["status"]:
                sets += ["status = %s", "status_changed_at = UTC_TIMESTAMP()", "status_changed_by = %s"]
                params += [status, admin_id]
        if "admin_note" in changes:
            sets.append("admin_note = %s")
            params.append(clean_note(changes["admin_note"]))
        if sets:
            cur.execute(f"UPDATE suggestions SET {', '.join(sets)} WHERE id = %s", (*params, suggestion_id))
    return admin_get(conn, suggestion_id)


def admin_delete(conn, suggestion_id):
    with conn.cursor() as cur:
        cur.execute("DELETE FROM suggestions WHERE id = %s", (clean_id(suggestion_id),))
        if not cur.rowcount:
            raise SuggestionError("No encontré esa sugerencia.", 404)
