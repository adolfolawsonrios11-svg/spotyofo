# -*- coding: utf-8 -*-
"""Pruebas de «continuar donde quedó» (guardar y restaurar el estado del reproductor).

Uso:
  python tests_resume.py                                  revisa los archivos (no toca nada)
  python tests_resume.py http://127.0.0.1:5050            además revisa lo que sirve la app (solo lectura)
  python tests_resume.py http://127.0.0.1:5050 --chrome "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe"
                                                          además corre resume_e2e.mjs en un Chrome real
                                                          (cuenta demo; recarga, cierra y reabre, radio, pista borrada...)

No crea cuentas, no escribe en la base y no toca el audio. Las pruebas de navegador usan la cuenta demo
y un perfil temporal de Chrome que se borra al terminar.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("base", nargs="?", default="")
ap.add_argument("--chrome", default="")
args = ap.parse_args()
BASE = args.base.rstrip("/")
ok = True
count = 0


def check(name, cond, info=""):
    global ok, count
    count += 1
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  -> {str(info)[:350]}"))


player = (ROOT / "static/js/player.js").read_text(encoding="utf-8")
ui = (ROOT / "static/js/ui.js").read_text(encoding="utf-8")
main = (ROOT / "static/js/main.js").read_text(encoding="utf-8")
index = (ROOT / "templates/index.html").read_text(encoding="utf-8")

start = player.find("// ---------- continuar donde quedó ----------")
end = player.find("// ---------- API pública ----------")
section = player[start:end] if 0 <= start < end else ""
restore = section[section.find("function restoreSession"):section.find("function setResumeUser")] if section else ""
save = section[section.find("function saveResume"):section.find("function scheduleResumeSave")] if section else ""

# ---- archivos ----
check("player.js tiene la sección «continuar donde quedó»", bool(section) and len(section) > 3000, len(section))
check("la clave incluye la cuenta (spotyofo-resume:<id>)", 'RESUME_PREFIX = "spotyofo-resume:"' in player and "`${RESUME_PREFIX}${uid}`" in section)
check("sin cuenta (resumeUser) no se guarda ni se restaura", "if (!resumeUser" in save and "if (!resumeUser || restoring || radio || current()" in restore)
check("el estado guarda pista, posición, cola, índice, aleatorio y repetir",
      all(token in save for token in ("pos:", "queue,", "index,", "shuffle: state.shuffle", "repeat: state.repeat", "kind: \"track\"", "kind: \"radio\"")))
check("la radio guarda solo la emisora (sin posición)", re.search(r'kind: "radio", station: pickStation', save) is not None and "pos:" not in save[save.find('kind: "radio"'):save.find("} else {")])
check("la cola guardada es una ventana acotada", "RESUME_BEFORE = 10" in player and "RESUME_AFTER = 90" in player and "Math.min(state.queue.length, state.index + RESUME_AFTER + 1)" in save)
check("no se guardan archivos locales del navegador (blob)", 'track.source !== "local"' in section and "RESUME_AUDIO_RE" in section)
check("la posición se guarda hacia abajo (el segundo visible no sube)", "Math.floor(pos * 10) / 10" in save)
check("guarda cada ~4 s mientras suena (timeupdate)", "RESUME_SAVE_MS = 4000" in player and "now - lastResumeSave >= RESUME_SAVE_MS" in player)
for event in ('"pause"', '"seeked"'):
    check(f"guarda en el evento {event} del audio", f'el.addEventListener({event}' in player and "saveResume()" in player[player.find(f'el.addEventListener({event}'):][:700])
check("guarda al cambiar el estado (pista, cola, aleatorio, repetir)", 'if (name === "state") scheduleResumeSave();' in player)
check("guarda en pagehide, beforeunload, freeze y visibilitychange:hidden",
      all(token in player for token in ('window.addEventListener("pagehide", saveResume)', 'window.addEventListener("beforeunload", saveResume)', 'document.addEventListener("freeze", saveResume)')) and re.search(r'visibilitychange", \(\) => \{\s*if \(document\.hidden\) saveResume\(\);', player) is not None)
check("restaurar NUNCA reproduce (sin play() en restoreSession)", ".play(" not in restore and "playIndex(" not in restore and "resume()" not in restore, restore.count(".play("))
check("restaurar deja el estado en pausa (playing false, want false)", 'status: "paused", playing: false, want: false' in restore and "state.playing = true" not in restore and "rec.want = true" not in restore)
check("restaurar hace seek a la posición guardada", "el.currentTime = pos" in restore and "loadedmetadata" in restore)
check("restaurar actualiza Media Session y el estado visible", "syncMediaSession(track)" in restore and "updatePlaybackState()" in restore and 'emit("state", snapshot())' in restore and 'emit("time"' in restore)
check("restaurar carga solo metadatos (preload metadata)", 'el.preload = "metadata"' in restore)
check("restaurar usa trackSrc: liviano si el ahorro de datos está activo", "loadInto(deck, track)" in restore and "lite_url" in player[player.find("function trackSrc"):][:300])
check("pista inexistente o sin permiso: se descarta sin avisos", "function discardRestored" in section and "dropResume()" in section and 'emit("notice"' not in section and 'emit("error"' not in section)
check("sin red no se descarta (descargas offline)", "navigator.onLine === false" in restore)
check("el error de la pista restaurada no dispara recover()", "restoring && restoring.deck === deck" in player)
check("lo dañado, ajeno o de más de 30 días se borra", "RESUME_MAX_AGE = 30" in player and "String(raw.uid) !== resumeUser" in section and "dropResume()" in section)
check("solo se aceptan rutas propias del sitio (validación al leer)", "RESUME_AUDIO_RE" in section and "RESUME_COVER_RE" in section and "RESUME_LITE_RE" in section)
check("API pública: setResumeUser, restoreSession, clearResume", all(f"    {name},\n" in player[player.find("return {\n    on,"):] for name in ("setResumeUser", "restoreSession", "clearResume")))
check("si el usuario toca otra cosa, se cancela la restauración", player.count("cancelRestore();") >= 3)
check("ui.js restaura tras conocer la cuenta (loadMe)", "player.setResumeUser(me.user.id);" in ui and "player.restoreSession();" in ui and ui.find("player.setResumeUser(me.user.id)") > ui.find("loadMe()\n      .then"))
check("ui.js sin red al abrir igual muestra la última pista", 'localStorage.getItem("spotyofo-uid")' in ui and "player.restoreSession();" in ui[ui.find("Sin conexión al abrir"):][:600])
check("ui.js borra el estado al cerrar sesión", "player.clearResume();" in ui[ui.find("async function logout"):][:900])
check("sin scripts inline en index.html (CSP script-src 'self')", not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", index), re.findall(r"<script[^>]*>", index)[:3])
check("sin eval ni new Function en el código nuevo", "eval(" not in section and "new Function" not in section)
check("versión de módulos 20261201a en main.js, player.js y ui.js", all("20261201a" in text for text in (main, player, ui)) and "20261127a" not in main + player + ui)
check("el estado viejo del reproductor (spotyofo-player) sigue igual", 'const PREFS_KEY = "spotyofo-player"' in player and "savePrefs()" in player)

# ---- app viva (solo lectura) ----
if BASE:
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None

    opener = urllib.request.build_opener(NoRedirect)

    def get(path):
        req = urllib.request.Request(BASE + path, headers={"User-Agent": "Mozilla/5.0 Chrome/130"})
        try:
            with opener.open(req, timeout=20) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    st, h, body = get("/static/js/player.js?v=20261201a")
    text = body.decode("utf-8", "replace")
    check("GET player.js 200 con la sección nueva", st == 200 and "spotyofo-resume:" in text and "restoreSession" in text, st)
    st, h, body = get("/static/js/ui.js?v=20261201a")
    check("GET ui.js 200 con la restauración", st == 200 and b"player.restoreSession()" in body, st)
    st, h, body = get("/static/js/main.js")
    check("GET main.js importa la versión nueva", st == 200 and b"?v=20261201a" in body, st)
    st, h, body = get("/login")
    csp = h.get("Content-Security-Policy") or h.get("content-security-policy") or ""
    check("CSP script-src 'self' sin unsafe-inline", "script-src 'self'" in csp and "unsafe-inline" not in csp.split("script-src")[1].split(";")[0], csp)
    st, h, body = get("/sw.js")
    check("GET /sw.js 200", st == 200 and b"spotyofo-offline-audio" in body, st)

# ---- navegador real (opcional) ----
if args.chrome:
    node = shutil.which("node")
    check("node disponible para la prueba de navegador", bool(node))
    if node and BASE:
        out = tempfile.mkdtemp(prefix="reanudar_e2e_")
        proc = subprocess.run([node, str(ROOT / "resume_e2e.mjs"), args.chrome, out, BASE], capture_output=True, text=True, timeout=900, cwd=str(ROOT))
        lines = [ln for ln in proc.stdout.splitlines() if ln.startswith(("PASS ", "FAIL "))]
        for ln in lines:
            check("e2e " + ln[5:].split("  -> ")[0], ln.startswith("PASS "), ln)
        check("e2e terminó sin caerse", proc.returncode == 0 and lines, proc.stderr[-300:])
        shutil.rmtree(out, ignore_errors=True)
    elif node:
        check("--chrome necesita la URL de la app", False)

print(f"\n{'TODO OK' if ok else 'HAY FALLAS'} {count} comprobaciones")
sys.exit(0 if ok else 1)
