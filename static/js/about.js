// Acerca de, formulario de sugerencias («Mis sugerencias») y bandeja del administrador.
// Todo texto que escribió una persona se inserta SIEMPRE con esc() (nunca como HTML) y sin scripts en línea (CSP).

const AUTHOR = "Adolfo Lawson Ríos";
const YEAR = "2026";
const MESSAGE_MIN = 10;
const MESSAGE_MAX = 2000;
const SUBJECT_MAX = 120;
const NOTE_MAX = 1000;

const CATEGORIES = [
  ["sugerencia", "Sugerencia"],
  ["error", "Error"],
  ["cancion", "Pedido de canción"],
  ["otro", "Otro"],
];
const STATUSES = [
  ["nueva", "Nueva"],
  ["leida", "Leída"],
  ["en_curso", "En curso"],
  ["resuelta", "Resuelta"],
  ["descartada", "Descartada"],
];
const FEATURES = [
  "Biblioteca compartida con álbumes, artistas y géneros",
  "Listas, Me gusta e historial propios de cada cuenta",
  "Radio en vivo y Archivo de Equipo",
  "Versión liviana y descargas para escuchar sin internet",
  "Ecualizador y ajustes de audio",
  "Compartir canciones y discos con otras cuentas",
  "Tema claro y oscuro; se instala en el celular y el computador",
];

export function createAbout({ api, view, esc, showToast, openModal, closeModal, go, isAdmin, isDemo, paintNew }) {
  const state = { filters: { status: "", category: "", q: "", page: 1 }, searchTimer: 0, loadToken: 0 };
  const label = (list, key) => (list.find(([value]) => value === key) || [key, key])[1];

  function appVersion() {
    return document.querySelector('meta[name="app-version"]')?.content || "";
  }

  // «Chrome · Windows» a partir del User-Agent (el texto completo queda en el atributo title).
  function deviceLabel(ua) {
    const text = String(ua || "");
    if (!text) return "—";
    const browser = /Edg\//.test(text) ? "Edge" : /OPR\//.test(text) ? "Opera" : /Firefox\//.test(text) ? "Firefox"
      : /Chrome\//.test(text) ? "Chrome" : /Safari\//.test(text) ? "Safari" : "Navegador";
    const system = /Android/.test(text) ? "Android" : /iPhone|iPad/.test(text) ? "iOS" : /Windows/.test(text) ? "Windows"
      : /Mac OS X/.test(text) ? "macOS" : /Linux/.test(text) ? "Linux" : "";
    const phone = /Mobile/.test(text) ? " (móvil)" : "";
    return `${browser}${system ? ` · ${system}` : ""}${phone}`;
  }

  // ---------- Acerca de ----------

  function formHtml() {
    return `
      <form class="sug-form" data-sug-form novalidate>
        <fieldset class="sug-cats">
          <legend>Categoría</legend>
          <div class="sug-cat-row">
            ${CATEGORIES.map(([value, text], index) => `<label class="sug-cat-opt"><input type="radio" name="category" value="${value}"${index === 0 ? " checked" : ""}><span>${esc(text)}</span></label>`).join("")}
          </div>
        </fieldset>
        <label class="sug-field">
          <span>Asunto <small>(opcional)</small></span>
          <input name="subject" maxlength="${SUBJECT_MAX}" autocomplete="off" placeholder="Ej.: Quiero poder ordenar mis listas">
        </label>
        <label class="sug-field">
          <span>Mensaje</span>
          <textarea name="message" rows="6" maxlength="${MESSAGE_MAX}" required aria-describedby="sug-hint sug-error" placeholder="Cuéntanos con calma: qué quieres mejorar, qué falló o qué canción te gustaría escuchar."></textarea>
        </label>
        <div class="sug-foot">
          <p class="sug-hint" id="sug-hint"><span data-sug-count>0</span> / ${MESSAGE_MAX} · mínimo ${MESSAGE_MIN}</p>
          <button type="submit" class="btn solid">Enviar sugerencia</button>
        </div>
        <p class="sug-error" id="sug-error" role="alert" data-sug-error></p>
      </form>`;
  }

  function demoNotice() {
    return `<div class="sug-demo" role="note">
      <strong>La cuenta demo no puede enviar sugerencias.</strong>
      <p>Está pensada para que pruebes la aplicación y se reinicia cada noche. Si quieres escribirnos, usa tu propia cuenta.</p>
    </div>`;
  }

  function aboutHtml() {
    const version = appVersion();
    return `
      <div class="about">
        <header class="about-hero">
          <img class="about-logo" src="/static/favicon.svg" alt="" width="84" height="84">
          <div class="about-id">
            <p class="kicker">Acerca de</p>
            <h1 class="about-title">OFO Music</h1>
            <p class="about-tag">Tu música, tus listas y tus Me gusta.</p>
            <ul class="about-chips" aria-label="Datos del programa">
              <li class="about-chip is-free">Software libre y gratuito</li>
              ${version ? `<li class="about-chip">Versión <code>${esc(version)}</code></li>` : ""}
              <li class="about-chip">© ${YEAR}</li>
            </ul>
          </div>
        </header>
        <div class="about-grid">
          <section class="about-card" aria-labelledby="about-what">
            <h2 id="about-what">Qué hace</h2>
            <p>OFO Music es una aplicación para escuchar y organizar música desde el navegador, el celular o el computador. Cada cuenta guarda sus propias listas, Me gusta e historial, y el catálogo es compartido.</p>
            <ul class="about-feats">${FEATURES.map((text) => `<li>${esc(text)}</li>`).join("")}</ul>
          </section>
          <section class="about-card about-author" aria-labelledby="about-who">
            <h2 id="about-who">Autor</h2>
            <p class="about-by">Desarrollado por</p>
            <p class="about-name">${esc(AUTHOR)}</p>
            <p class="about-year">${YEAR}</p>
            <p class="fine">Es software libre y gratuito: úsalo, compártelo y ayúdanos a mejorarlo con tus ideas.</p>
          </section>
        </div>
        <section class="about-card sug-card" id="about-form-card" aria-labelledby="sug-title">
          <h2 id="sug-title">Enviar sugerencia</h2>
          <p class="sug-lead">¿Una idea, un error o una canción que falta? Escríbenos; el administrador lee cada mensaje.</p>
          ${isDemo() ? demoNotice() : formHtml()}
        </section>
        ${isDemo() ? "" : `<section class="about-card" aria-labelledby="mine-title">
          <h2 id="mine-title">Mis sugerencias</h2>
          <div id="about-mine" aria-live="polite"><p class="empty">Cargando…</p></div>
        </section>`}
      </div>`;
  }

  function mineHtml(items) {
    if (!items.length) return `<p class="empty">Todavía no enviaste ninguna sugerencia.</p>`;
    return `<ul class="mine-list">${items.map((item) => `
      <li class="mine-item">
        <details>
          <summary>
            <span class="mine-main">
              <span class="mine-title">${esc(item.subject || firstLine(item.message))}</span>
              <span class="mine-meta">${esc(item.category_label)} · <time datetime="${esc(item.created_at)}">${esc(item.created_label)}</time></span>
            </span>
            <span class="sug-pill is-${esc(item.status)}">${esc(item.status_label)}</span>
          </summary>
          <p class="sug-message">${esc(item.message)}</p>
        </details>
      </li>`).join("")}</ul>`;
  }

  function firstLine(text) {
    const line = String(text || "").split("\n")[0].trim();
    return line.length > 70 ? `${line.slice(0, 69)}…` : line;
  }

  async function loadMine() {
    const box = document.getElementById("about-mine");
    if (!box) return;
    try {
      const data = await api.mySuggestions();
      const again = document.getElementById("about-mine");
      if (again) again.innerHTML = mineHtml(data.items || []);
    } catch (error) {
      box.innerHTML = `<p class="empty">${esc(error.message)}</p>`;
    }
  }

  function setError(form, message, fieldName) {
    const out = form.querySelector("[data-sug-error]");
    out.textContent = message || "";
    form.querySelectorAll("[aria-invalid]").forEach((el) => el.removeAttribute("aria-invalid"));
    const field = fieldName ? form.elements[fieldName] : null;
    if (message && field && field.setAttribute) {
      field.setAttribute("aria-invalid", "true");
      field.focus();
    }
  }

  function successHtml(item) {
    return `<div class="sug-done" role="status" tabindex="-1">
      <span class="sug-done-icon" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg></span>
      <h3>¡Gracias! Recibimos tu mensaje</h3>
      <p>Quedó registrado como <strong>${esc(item.category_label)}</strong> el <time datetime="${esc(item.created_at)}">${esc(item.created_label)}</time> (hora de Chile). Puedes ver su estado más abajo, en «Mis sugerencias».</p>
      <blockquote class="sug-quote">${esc(item.subject ? `${item.subject} — ` : "")}${esc(firstLine(item.message))}</blockquote>
      <button type="button" class="btn ghost" data-sug="again">Escribir otra</button>
    </div>`;
  }

  async function submitForm(form) {
    const data = new FormData(form);
    const category = String(data.get("category") || "");
    const subject = String(data.get("subject") || "");
    const message = String(data.get("message") || "");
    setError(form, "");
    if (!category) return setError(form, "Elige una categoría.", "category");
    if (message.trim().length < MESSAGE_MIN) return setError(form, `Cuéntanos un poco más: el mensaje necesita al menos ${MESSAGE_MIN} caracteres.`, "message");
    if (message.trim().length > MESSAGE_MAX) return setError(form, `El mensaje admite hasta ${MESSAGE_MAX} caracteres.`, "message");
    const button = form.querySelector("button[type='submit']");
    button.disabled = true;
    try {
      const result = await api.sendSuggestion({ category, subject, message });
      const card = document.getElementById("about-form-card");
      if (card) {
        card.querySelector(".sug-form")?.replaceWith(Object.assign(document.createElement("div"), { innerHTML: successHtml(result.item) }).firstElementChild);
        card.querySelector(".sug-done")?.focus?.();
      }
      showToast("Mensaje enviado. ¡Gracias!");
      await loadMine();
    } catch (error) {
      setError(form, error.message, error.data?.field);
    } finally {
      button.disabled = false;
    }
  }

  // ---------- Bandeja del administrador ----------

  const filterParams = () => {
    const f = state.filters;
    const params = {};
    if (f.status) params.status = f.status;
    if (f.category) params.category = f.category;
    if (f.q) params.q = f.q;
    if (f.page > 1) params.page = String(f.page);
    return params;
  };

  function statsHtml(counts) {
    const total = counts?.total || 0;
    const chip = (value, text, n) => `<button type="button" class="sug-stat is-${value || "todas"}${state.filters.status === value ? " is-on" : ""}" data-sug="status" data-value="${value}" aria-pressed="${state.filters.status === value}"><strong>${n}</strong><span>${esc(text)}</span></button>`;
    return chip("", "Todas", total) + STATUSES.map(([value, text]) => chip(value, text, counts?.[value] || 0)).join("");
  }

  function rowHtml(item) {
    const subject = item.subject || firstLine(item.message);
    const preview = item.subject ? firstLine(item.message) : "";
    return `<tr class="${item.status === "nueva" ? "is-new" : ""}" data-sug-href="#/suggestions/${item.id}">
      <td data-label="Fecha"><time datetime="${esc(item.created_at)}">${esc(item.created_label)}</time></td>
      <td data-label="Usuario"><strong>${esc(item.display_name)}</strong><span class="sug-sub">@${esc(item.username)}${item.user_deleted ? " · cuenta eliminada" : ""}</span></td>
      <td data-label="Categoría"><span class="sug-catchip is-${esc(item.category)}">${esc(item.category_label)}</span></td>
      <td data-label="Asunto" class="sug-subject"><a href="#/suggestions/${item.id}">${esc(subject)}</a>${preview ? `<span class="sug-sub">${esc(preview)}</span>` : ""}</td>
      <td data-label="Estado"><span class="sug-pill is-${esc(item.status)}">${esc(item.status_label)}</span></td>
    </tr>`;
  }

  function resultsHtml(data) {
    const f = state.filters;
    const filtered = Boolean(f.status || f.category || f.q);
    if (!data.items.length) {
      return `<p class="empty">${filtered ? "Ninguna sugerencia coincide con esos filtros." : "Todavía no hay sugerencias. Cuando alguien escriba desde «Acerca de», aparecerá aquí."}</p>`;
    }
    const pager = data.pages > 1 ? `<nav class="sug-pager" aria-label="Páginas">
      <button type="button" class="btn ghost small" data-sug="page" data-page="${data.page - 1}"${data.page <= 1 ? " disabled" : ""}>Anterior</button>
      <span>Página ${data.page} de ${data.pages}</span>
      <button type="button" class="btn ghost small" data-sug="page" data-page="${data.page + 1}"${data.page >= data.pages ? " disabled" : ""}>Siguiente</button>
    </nav>` : "";
    return `<p class="sug-total">${data.total === 1 ? "1 sugerencia" : `${data.total} sugerencias`}${filtered ? " con estos filtros" : ""}. Horas en Chile.</p>
      <div class="sug-table-wrap"><table class="sug-table">
        <thead><tr><th scope="col">Fecha</th><th scope="col">Usuario</th><th scope="col">Categoría</th><th scope="col">Asunto</th><th scope="col">Estado</th></tr></thead>
        <tbody>${data.items.map(rowHtml).join("")}</tbody>
      </table></div>${pager}`;
  }

  async function fetchInbox() {
    const token = ++state.loadToken;
    const data = await api.adminSuggestions(filterParams());
    if (token !== state.loadToken) return null;
    paintNew(data.new);
    return data;
  }

  async function renderInbox() {
    const data = await fetchInbox();
    return `
      <div class="about sug-inbox">
        <h1 class="hello">Sugerencias</h1>
        <p class="lead">Lo que escriben los usuarios desde «Acerca de». Solo tú puedes verlo.</p>
        <div class="sug-stats" id="sug-stats" role="group" aria-label="Filtrar por estado">${statsHtml(data.counts)}</div>
        <form class="sug-filters" role="search" data-sug-filters>
          <label class="sr-only" for="sug-q">Buscar</label>
          <input id="sug-q" type="search" placeholder="Buscar por asunto, mensaje o usuario" value="${esc(state.filters.q)}" maxlength="80" autocomplete="off">
          <label class="sr-only" for="sug-cat">Categoría</label>
          <select id="sug-cat"><option value="">Todas las categorías</option>${CATEGORIES.map(([value, text]) => `<option value="${value}"${state.filters.category === value ? " selected" : ""}>${esc(text)}</option>`).join("")}</select>
          <button type="button" class="btn ghost small" data-sug="clear">Limpiar filtros</button>
        </form>
        <div id="sug-results" aria-live="polite">${resultsHtml(data)}</div>
      </div>`;
  }

  async function refreshInbox(scroll = false) {
    const box = document.getElementById("sug-results");
    if (!box) return;
    try {
      const data = await fetchInbox();
      if (!data) return;
      box.innerHTML = resultsHtml(data);
      const stats = document.getElementById("sug-stats");
      if (stats) stats.innerHTML = statsHtml(data.counts);
      if (scroll) box.scrollIntoView({ block: "start" });
    } catch (error) {
      box.innerHTML = `<p class="empty">${esc(error.message)}</p>`;
    }
  }

  function detailHtml(item) {
    return `
      <div class="about sug-inbox">
        <a class="back-link" href="#/suggestions">← Volver a Sugerencias</a>
        <article class="sug-detail" aria-labelledby="sug-h1">
          <header class="sug-detail-head">
            <div class="sug-chips"><span class="sug-catchip is-${esc(item.category)}">${esc(item.category_label)}</span><span class="sug-pill is-${esc(item.status)}">${esc(item.status_label)}</span></div>
            <h1 class="sug-h1" id="sug-h1">${esc(item.subject || "(Sin asunto)")}</h1>
          </header>
          <dl class="sug-meta">
            <div><dt>Enviada</dt><dd><time datetime="${esc(item.created_at)}">${esc(item.created_label)}</time> <span class="sug-sub">hora de Chile</span></dd></div>
            <div><dt>Usuario</dt><dd><strong>${esc(item.display_name)}</strong> <span class="sug-sub">@${esc(item.username)}${item.user_deleted ? " · cuenta eliminada" : ""}</span></dd></div>
            <div><dt>Versión de la app</dt><dd>${item.app_version ? `<code>${esc(item.app_version)}</code>` : "—"}</dd></div>
            <div><dt>Dispositivo</dt><dd title="${esc(item.user_agent)}">${esc(deviceLabel(item.user_agent))}</dd></div>
            <div><dt>Último cambio de estado</dt><dd>${item.status_changed_label ? `<time datetime="${esc(item.status_changed_at)}">${esc(item.status_changed_label)}</time>` : "—"}</dd></div>
          </dl>
          <section aria-labelledby="sug-msg-h"><h2 id="sug-msg-h" class="sug-h2">Mensaje</h2><p class="sug-message">${esc(item.message)}</p></section>
          <form class="sug-edit" data-sug-edit data-id="${item.id}">
            <h2 class="sug-h2">Gestión</h2>
            <label class="sug-field"><span>Estado</span>
              <select name="status">${STATUSES.map(([value, text]) => `<option value="${value}"${item.status === value ? " selected" : ""}>${esc(text)}</option>`).join("")}</select>
            </label>
            <label class="sug-field"><span>Nota interna <small>(solo la ve el administrador)</small></span>
              <textarea name="admin_note" rows="4" maxlength="${NOTE_MAX}" placeholder="Ej.: Lo vamos a incluir en la próxima versión.">${esc(item.admin_note)}</textarea>
            </label>
            <div class="sug-actions">
              <button type="submit" class="btn solid">Guardar cambios</button>
              <button type="button" class="btn ghost danger-text" data-sug="delete" data-id="${item.id}">Borrar sugerencia</button>
            </div>
          </form>
        </article>
      </div>`;
  }

  async function renderDetail(id, { auto = true } = {}) {
    let { item } = await api.adminSuggestion(id);
    if (auto && item.status === "nueva") {
      // Abrirla la marca como leída; el contador baja. Se puede volver a poner en «Nueva» desde Estado.
      const result = await api.updateSuggestion(id, { status: "leida" });
      item = result.item;
      paintNew(result.new);
    }
    return detailHtml(item);
  }

  async function saveDetail(form) {
    const id = form.dataset.id;
    const button = form.querySelector("button[type='submit']");
    button.disabled = true;
    try {
      const result = await api.updateSuggestion(id, { status: form.elements.status.value, admin_note: form.elements.admin_note.value });
      paintNew(result.new);
      view.innerHTML = detailHtml(result.item);
      showToast("Cambios guardados");
      view.querySelector("[data-sug-edit] button[type='submit']")?.focus();
    } catch (error) {
      showToast(error.message);
    } finally {
      button.disabled = false;
    }
  }

  function confirmDelete(id) {
    openModal({
      title: "Borrar sugerencia",
      confirm: "Borrar",
      danger: true,
      body: `<p>Se borrará este mensaje para siempre. No se puede deshacer.</p>`,
      onSubmit: async () => {
        closeModal();
        const result = await api.deleteSuggestion(id);
        paintNew(result.new);
        showToast("Sugerencia borrada");
        go("#/suggestions");
      },
    });
  }

  // ---------- eventos (delegados en la vista) ----------

  function bind() {
    view.addEventListener("submit", (event) => {
      const form = event.target.closest("[data-sug-form], [data-sug-edit], [data-sug-filters]");
      if (!form) return;
      event.preventDefault();
      if (form.matches("[data-sug-form]")) submitForm(form).catch((error) => showToast(error.message));
      if (form.matches("[data-sug-edit]") && isAdmin()) saveDetail(form);
    });
    view.addEventListener("input", (event) => {
      const area = event.target.closest("[data-sug-form] textarea[name='message']");
      if (area) {
        const counter = view.querySelector("[data-sug-count]");
        if (counter) counter.textContent = String(area.value.length);
        return;
      }
      if (event.target.id === "sug-q" && isAdmin()) {
        clearTimeout(state.searchTimer);
        state.searchTimer = setTimeout(() => {
          state.filters.q = event.target.value.trim();
          state.filters.page = 1;
          refreshInbox();
        }, 280);
      }
    });
    view.addEventListener("change", (event) => {
      if (event.target.id === "sug-cat" && isAdmin()) {
        state.filters.category = event.target.value;
        state.filters.page = 1;
        refreshInbox();
      }
    });
    view.addEventListener("click", (event) => {
      const row = event.target.closest("tr[data-sug-href]");
      if (row && !event.target.closest("a") && isAdmin()) {
        go(row.dataset.sugHref);
        return;
      }
      const target = event.target.closest("[data-sug]");
      if (!target) return;
      const action = target.dataset.sug;
      if (action === "again") {
        const card = document.getElementById("about-form-card");
        card?.querySelector(".sug-done")?.replaceWith(Object.assign(document.createElement("div"), { innerHTML: formHtml() }).firstElementChild);
        card?.querySelector("textarea")?.focus();
      }
      if (!isAdmin()) return;
      if (action === "status") {
        state.filters.status = target.dataset.value;
        state.filters.page = 1;
        refreshInbox();
      }
      if (action === "page") {
        state.filters.page = Number(target.dataset.page) || 1;
        refreshInbox(true);
      }
      if (action === "clear") {
        state.filters = { status: "", category: "", q: "", page: 1 };
        const q = document.getElementById("sug-q");
        const cat = document.getElementById("sug-cat");
        if (q) q.value = "";
        if (cat) cat.value = "";
        refreshInbox();
      }
      if (action === "delete") confirmDelete(target.dataset.id);
    });
  }

  return {
    bind,
    renderAbout: async () => aboutHtml(),
    afterAbout: () => (isDemo() ? null : loadMine()),
    renderInbox,
    renderDetail,
  };
}
