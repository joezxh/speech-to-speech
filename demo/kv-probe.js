// @ts-check
/**
 * Streaming KV probe status panel (plan W8 / D7).
 *
 * Observability-only UI for server `kv_probe` WS events. It mirrors the
 * turn-latency flow: `s2s-realtime-client.js` relays the raw envelope as a
 * "kv-probe" client event, `main.js` forwards it to {@link handleKvProbeMessage},
 * and this module owns every DOM update. Nothing here may throw into the WS
 * dispatch or affect the conversation/audio path.
 *
 * The module is framework-free and dependency-free. It renders with explicit
 * createElement calls + textContent (so server strings are never parsed as
 * HTML); {@link escapeHtml} is exported for parity with ui/dom.js and tests.
 */

const STORAGE_KEY = "s2s.kvProbe.collapsed";
const MAX_EVENTS = 20;

/** @type {ReadonlyArray<[string, string]>} */
const PROB_BARS = [
  ["w", "等待 W"],
  ["b", "附和 B"],
  ["s", "发言 S"],
  ["i", "打断 I"],
];

const KNOWN_EVENT_TYPES = new Set([
  "partial_probe",
  "final_probe",
  "decision",
  "error",
  "lcp_invalidate",
  "overlap_probe",
]);

/** Escape text for safe insertion into an HTML string. The panel itself uses
 *  textContent, but callers/tests can reuse this helper.
 * @param {unknown} value
 * @returns {string}
 */
export function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/** @param {unknown} value @returns {number | null} */
function finiteNumber(value) {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

/** Coerce a 0..1 probability; out-of-range values are clamped.
 * @param {unknown} value
 * @returns {number | null}
 */
function probability(value) {
  const n = finiteNumber(value);
  if (n === null) return null;
  return Math.min(1, Math.max(0, n));
}

/** Format an event timestamp as local HH:mm:ss. Accepts epoch seconds, epoch
 *  milliseconds, ISO strings, or Date; missing/invalid values use "now" so a
 *  received row always has a readable time.
 * @param {unknown} ts
 * @returns {string}
 */
function formatClock(ts) {
  let date = null;
  if (ts instanceof Date) {
    date = ts;
  } else if (typeof ts === "number" && Number.isFinite(ts)) {
    date = new Date(ts < 1e12 ? ts * 1000 : ts);
  } else if (typeof ts === "string" && ts.trim()) {
    const asNumber = Number(ts);
    if (Number.isFinite(asNumber)) {
      date = new Date(asNumber < 1e12 ? asNumber * 1000 : asNumber);
    } else {
      const parsed = Date.parse(ts);
      if (Number.isFinite(parsed)) date = new Date(parsed);
    }
  }
  if (!date || Number.isNaN(date.getTime())) date = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
}

/** @param {unknown} value @returns {string} */
function asString(value) {
  return typeof value === "string" ? value : "";
}

/** Never throw while serializing a row's JSON detail (cyclic/BigInt payloads).
 * @param {unknown} value
 * @returns {string}
 */
function safeJson(value) {
  try {
    return JSON.stringify(value, null, 2) ?? String(value);
  } catch {
    try {
      return String(value);
    } catch {
      return "[unserializable event]";
    }
  }
}

/** Storage wrapper that stays silent in Node tests and when storage is blocked. */
const defaultStorage = {
  /** @param {string} key @returns {string | null} */
  getItem(key) {
    try {
      return globalThis.localStorage ? globalThis.localStorage.getItem(key) : null;
    } catch {
      return null;
    }
  },
  /** @param {string} key @param {string} value */
  setItem(key, value) {
    try {
      if (globalThis.localStorage) {
        globalThis.localStorage.setItem(key, value);
        return;
      }
    } catch {
      /* fall through to the in-memory copy */
    }
    memoryStorage.set(key, String(value));
  },
};

/** Used only when no global localStorage is available. */
const memoryStorage = new Map();

/** A flat message is accepted only when it carries recognizable probe fields,
 *  so `{type:"kv_probe"}` alone does not render an empty row.
 * @param {unknown} value
 * @returns {value is Record<string, unknown>}
 */
function isProbeShape(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return false;
  const record = /** @type {Record<string, unknown>} */ (value);
  if (typeof record.event_type === "string" && KNOWN_EVENT_TYPES.has(record.event_type)) return true;
  return ["decision", "probabilities", "lcp", "probe_ms", "confidence"]
    .some((key) => record[key] !== undefined && record[key] !== null);
}

/** Extract the inner probe event from any supported envelope:
 *  - `{type:"kv_probe", event:{...}}`
 *  - `{type:"kv-probe", event:{...}}`
 *  - flat `{type:"kv_probe", event_type:"decision", ...}`
 * Returns null for unknown/malformed input.
 * @param {unknown} data
 * @returns {Record<string, any> | null}
 */
export function extractKvProbeEvent(data) {
  if (!data || typeof data !== "object" || Array.isArray(data)) return null;
  const message = /** @type {Record<string, any>} */ (data);
  if (message.type !== "kv_probe" && message.type !== "kv-probe") return null;
  if (message.event && typeof message.event === "object" && !Array.isArray(message.event)) {
    return /** @type {Record<string, any>} */ (message.event);
  }
  return isProbeShape(message) ? message : null;
}

/**
 * @typedef {Object} KvProbePanelOptions
 * @property {HTMLElement} [container] Existing `#kv-probe-panel` element to render into.
 * @property {HTMLElement} [parent] Parent for a self-created panel (defaults to document.body).
 * @property {Document} [document] Document injection for the fake-DOM unit tests.
 * @property {{getItem(key: string): (string|null), setItem(key: string, value: string): void}} [storage]
 */

class KvProbePanel {
  /** @param {KvProbePanelOptions} [options] */
  constructor(options = {}) {
    const doc = options.document
      || (typeof document !== "undefined" ? document : null);
    if (!doc || typeof doc.createElement !== "function") {
      throw new Error("KvProbePanel requires a DOM document");
    }
    /** @type {Document} */
    this._doc = doc;
    this._storage = options.storage || defaultStorage;

    /** Newest-first event ring (capped at MAX_EVENTS).
     * @type {Array<Record<string, any>>} */
    this.events = [];
    this.collapsed = this._storage.getItem(STORAGE_KEY) === "1";

    if (options.container) {
      /** @type {HTMLElement} */
      this.root = options.container;
      this.root.classList?.add?.("kv-probe-panel");
    } else {
      this.root = /** @type {HTMLElement} */ (doc.createElement("section"));
      this.root.className = "kv-probe-panel";
      const parent = options.parent || /** @type {HTMLElement | null} */ (doc.body);
      parent?.appendChild?.(this.root);
    }
    // Replace any stale/static children when re-initializing on the container.
    this.root.textContent = "";

    this._buildHeader();
    this._buildBody();
    this.setCollapsed(this.collapsed, { persist: false });
  }

  /** Create a child element with an optional class and text.
   * @param {string} tag
   * @param {string} [className]
   * @param {string} [text]
   * @returns {HTMLElement}
   */
  _el(tag, className, text) {
    const node = /** @type {HTMLElement} */ (this._doc.createElement(tag));
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  _buildHeader() {
    const head = this._el("div", "kv-probe-head");

    const badge = this._el("span", "kv-probe-badge");
    this.dotEl = this._el("span", "kv-probe-dot");
    this.dotEl.dataset.state = "idle";
    this.dotEl.title = "No probe events yet";
    const title = this._el("span", "kv-probe-title", "KV Probe");
    badge.append(this.dotEl, title);

    this.decisionEl = this._el("span", "kv-probe-decision", "—");
    this.decisionEl.title = "Latest W/B/S/I decision";

    this.confidenceEl = this._el("span", "kv-probe-conf", "—");
    this.confidenceEl.title = "Decision confidence";

    this.toggleBtn = /** @type {HTMLButtonElement} */ (this._el("button", "kv-probe-toggle"));
    this.toggleBtn.type = "button";
    this.toggleBtn.addEventListener("click", () => this.toggleCollapsed());

    head.append(badge, this.decisionEl, this.confidenceEl, this.toggleBtn);
    this.headEl = head;
    this.root.appendChild(head);
  }

  _buildBody() {
    const body = this._el("div", "kv-probe-body");

    // Four W/B/S/I mini probability bars; rows stay hidden until their key
    // appears in an event's probabilities map.
    this.barsEl = this._el("div", "kv-probe-bars");
    /** @type {Record<string, {row: HTMLElement, fill: HTMLElement, valueEl: HTMLElement}>} */
    this.barEls = {};
    for (const [key, label] of PROB_BARS) {
      const row = this._el("div", `kv-probe-bar kv-probe-bar-${key}`);
      const labelEl = this._el("span", "kv-probe-bar-label", label);
      const track = this._el("span", "kv-probe-bar-track");
      const fill = this._el("span", "kv-probe-bar-fill");
      fill.dataset.key = key;
      track.appendChild(fill);
      const valueEl = this._el("span", "kv-probe-bar-value", "—");
      row.append(labelEl, track, valueEl);
      row.hidden = true;
      this.barsEl.appendChild(row);
      this.barEls[key] = { row, fill, valueEl };
    }

    const metrics = this._el("div", "kv-probe-metrics");
    this.lcpEl = this._el("span", "kv-probe-metric kv-probe-lcp", "LCP —");
    this.lcpEl.title = "Longest-common-prefix cache hit rate";
    this.probeEl = this._el("span", "kv-probe-metric kv-probe-probe", "probe —");
    this.probeEl.title = "Latest probe round-trip time";
    metrics.append(this.lcpEl, this.probeEl);

    this.emptyEl = this._el("p", "kv-probe-hint", "Waiting for kv_probe events…");

    this.listEl = this._el("div", "kv-probe-events");

    body.append(this.barsEl, metrics, this.emptyEl, this.listEl);
    this.bodyEl = body;
    this.root.appendChild(body);
  }

  /** Fold/unfold the body and persist the preference.
   * @param {boolean} collapsed
   * @param {{persist?: boolean}} [options]
   */
  setCollapsed(collapsed, options = {}) {
    this.collapsed = collapsed;
    this.root.classList?.toggle?.("is-collapsed", collapsed);
    if (this.bodyEl) this.bodyEl.hidden = collapsed;
    if (this.toggleBtn) {
      this.toggleBtn.setAttribute("aria-expanded", String(!collapsed));
      this.toggleBtn.setAttribute(
        "aria-label",
        collapsed ? "Expand KV probe panel" : "Collapse KV probe panel",
      );
      this.toggleBtn.title = collapsed ? "Expand" : "Collapse";
      this.toggleBtn.textContent = collapsed ? "▸" : "▾";
    }
    if (options.persist !== false) {
      try {
        this._storage.setItem(STORAGE_KEY, collapsed ? "1" : "0");
      } catch {
        /* storage unavailable: preference simply does not persist */
      }
    }
  }

  toggleCollapsed() {
    this.setCollapsed(!this.collapsed);
  }

  /** Accept one normalized probe event and refresh every region.
   * @param {Record<string, any>} event
   */
  update(event) {
    const safeEvent = event && typeof event === "object" ? event : {};
    this.events.unshift(safeEvent);
    if (this.events.length > MAX_EVENTS) this.events.length = MAX_EVENTS;

    this._renderSummary(safeEvent);
    this.emptyEl.hidden = this.events.length > 0;
    this._renderList();
  }

  /** @param {Record<string, any>} event */
  _renderSummary(event) {
    const eventType = asString(event.event_type);
    const decision = asString(event.decision);

    this.decisionEl.textContent = decision || "—";
    this.decisionEl.dataset.state = decision ? decision.toLowerCase() : "idle";

    const probabilities = (event.probabilities
      && typeof event.probabilities === "object"
      && !Array.isArray(event.probabilities))
      ? /** @type {Record<string, unknown>} */ (event.probabilities)
      : null;

    let confidence = probability(event.confidence);
    if (confidence === null && decision && probabilities) {
      confidence = probability(probabilities[decision.toLowerCase()]);
    }
    this.confidenceEl.textContent = confidence === null
      ? "—"
      : `${Math.round(confidence * 100)}%`;

    if (eventType === "error") {
      const message = asString(event.error) || asString(event.message) || "Probe error";
      this.dotEl.dataset.state = "error";
      this.dotEl.title = message;
    } else {
      this.dotEl.dataset.state = "active";
      this.dotEl.title = eventType ? `Last event: ${eventType}` : "Probe event received";
    }

    for (const [key] of PROB_BARS) {
      const refs = this.barEls[key];
      const value = probabilities ? probability(probabilities[key]) : null;
      if (value === null) {
        refs.row.hidden = true;
        refs.fill.style.width = "0%";
        refs.valueEl.textContent = "—";
        refs.row.title = "";
        continue;
      }
      refs.row.hidden = false;
      refs.fill.style.width = `${Math.round(value * 100)}%`;
      refs.valueEl.textContent = `${Math.round(value * 100)}%`;
      const raw = finiteNumber(probabilities[key]);
      refs.row.title = `${key}=${raw === null ? String(probabilities[key]) : raw}`;
    }

    // LCP hit rate: prefer kept/(kept+tail), fall back to n_reused/(reused+decoded).
    const lcp = (event.lcp && typeof event.lcp === "object" && !Array.isArray(event.lcp))
      ? /** @type {Record<string, any>} */ (event.lcp)
      : null;
    /** @type {number | null} */
    let hitRate = null;
    /** @type {string} */
    let lcpTitle = "No LCP data";
    if (lcp) {
      const kept = finiteNumber(lcp.kept_tokens);
      const tail = finiteNumber(lcp.tail_tokens);
      const reused = finiteNumber(lcp.n_reused);
      const decoded = finiteNumber(lcp.n_decoded);
      if (kept !== null && tail !== null && kept + tail > 0) {
        hitRate = kept / (kept + tail);
      } else if (reused !== null && decoded !== null && reused + decoded > 0) {
        hitRate = reused / (reused + decoded);
      }
      const parts = [];
      if (lcp.lcp != null) parts.push(`lcp=${String(lcp.lcp).slice(0, 48)}`);
      if (kept !== null) parts.push(`kept=${kept}`);
      if (tail !== null) parts.push(`tail=${tail}`);
      if (reused !== null) parts.push(`reused=${reused}`);
      if (decoded !== null) parts.push(`decoded=${decoded}`);
      if (lcp.fully_hit != null) parts.push(`fully_hit=${Boolean(lcp.fully_hit)}`);
      if (parts.length) lcpTitle = parts.join(" · ");
    }
    this.lcpEl.textContent = hitRate === null
      ? "LCP —"
      : `LCP ${Math.round(hitRate * 100)}%`;
    this.lcpEl.title = lcpTitle;

    const probeMs = finiteNumber(event.probe_ms);
    this.probeEl.textContent = probeMs === null
      ? "probe —"
      : `probe ${Math.round(probeMs)} ms`;
    this.probeEl.title = probeMs === null ? "No probe timing" : `probe_ms=${probeMs}`;
  }

  _renderList() {
    this.listEl.textContent = "";
    for (const event of this.events) {
      this.listEl.appendChild(this._renderRow(event));
    }
  }

  /** @param {Record<string, any>} event @returns {HTMLElement} */
  _renderRow(event) {
    const row = this._el("div", "kv-probe-event");
    const eventType = asString(event.event_type);
    const decision = asString(event.decision);
    const probeMs = finiteNumber(event.probe_ms);

    if (eventType === "error") {
      row.classList.add("is-error");
      const message = asString(event.error) || asString(event.message);
      if (message) row.title = message;
    }

    const timeEl = this._el("span", "kv-probe-event-time", formatClock(event.ts));
    const typeEl = this._el("span", "kv-probe-event-type", eventType || "probe");
    row.append(timeEl, this._doc.createTextNode(" "), typeEl);

    if (decision) {
      const decisionEl = this._el("span", "kv-probe-event-decision", decision);
      row.append(this._doc.createTextNode(" "), decisionEl);
    }
    if (probeMs !== null) {
      const msEl = this._el("span", "kv-probe-event-ms", `${Math.round(probeMs)} ms`);
      row.append(this._doc.createTextNode(" "), msEl);
    }

    // Click a row to expand/collapse the raw JSON detail.
    const detail = /** @type {HTMLElement} */ (this._el("pre", "kv-probe-detail"));
    detail.hidden = true;
    detail.textContent = safeJson(event);
    row.appendChild(detail);
    row.addEventListener("click", () => {
      detail.hidden = !detail.hidden;
    });

    return row;
  }

  /** Test/teardown helper: detach the rendered tree. */
  destroy() {
    try {
      this.root.textContent = "";
    } catch {
      /* already gone */
    }
    try {
      this.root.remove?.();
    } catch {
      /* fake/old DOM without remove() */
    }
  }
}

/** @type {KvProbePanel | null} */
let activePanel = null;

/** Create (or recreate) the singleton panel the message handler updates.
 * @param {KvProbePanelOptions} [options]
 * @returns {KvProbePanel}
 */
export function createKvProbePanel(options = {}) {
  activePanel = new KvProbePanel(options);
  return activePanel;
}

/** Handle one raw WS envelope. Recognizes the nested and flat shells and the
 *  `kv_probe` / `kv-probe` type aliases. Never throws: malformed data is
 *  ignored and any rendering failure is contained so the WS loop survives.
 * @param {unknown} data
 */
export function handleKvProbeMessage(data) {
  try {
    const event = extractKvProbeEvent(data);
    if (!event) return;
    if (!activePanel) {
      // Embedders that only call the handler get a body-mounted panel. In a
      // DOM-less Node context there is simply nothing to render.
      if (typeof document === "undefined" || typeof document.createElement !== "function") {
        return;
      }
      activePanel = new KvProbePanel();
    }
    activePanel.update(event);
  } catch (error) {
    try {
      if (typeof console !== "undefined" && console.debug) {
        console.debug("[kv-probe] ignored malformed probe event:", error);
      }
    } catch {
      /* logging must never throw either */
    }
  }
}

/** Reset the singleton (unit tests and hot reload). */
export function resetKvProbePanel() {
  if (activePanel) {
    try {
      activePanel.destroy();
    } catch {
      /* ignore teardown errors */
    }
  }
  activePanel = null;
}
