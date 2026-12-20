// @ts-check
/**
 * Unit tests for demo/kv-probe.js (plan W8).
 *
 * The browser UI suites (turn-latency-ui.test.mjs etc.) drive Playwright,
 * which is not installed in this environment. These tests instead use a
 * minimal in-file fake DOM — the same zero-dependency spirit as the node:test
 * adapter suites — so `node --test tests/kv-probe.test.mjs` runs anywhere.
 */
import test from "node:test";
import assert from "node:assert/strict";

import {
  createKvProbePanel,
  handleKvProbeMessage,
  resetKvProbePanel,
  escapeHtml,
  extractKvProbeEvent,
} from "../kv-probe.js";

/* ───────────────────────── minimal fake DOM ─────────────────────────────── */

class FakeClassList {
  /** @param {FakeElement} el */
  constructor(el) {
    this._el = el;
  }
  add(...names) {
    for (const name of names) if (name) this._el._classes.add(name);
  }
  remove(...names) {
    for (const name of names) this._el._classes.delete(name);
  }
  toggle(name, force) {
    const has = this._el._classes.has(name);
    const want = force === undefined ? !has : Boolean(force);
    if (want) this.add(name);
    else this.remove(name);
    return want;
  }
  contains(name) {
    return this._el._classes.has(name);
  }
}

class FakeText {
  /** @param {string} text */
  constructor(text) {
    this.nodeType = 3;
    this.textContent = String(text);
  }
}

class FakeElement {
  /** @param {string} tagName */
  constructor(tagName) {
    this.nodeType = 1;
    this.tagName = String(tagName).toUpperCase();
    /** @type {Set<string>} */
    this._classes = new Set();
    /** @type {FakeElement[]} */
    this.children = [];
    /** @type {Array<FakeElement | FakeText>} */
    this.childNodes = [];
    /** @type {Record<string, string>} */
    this.attributes = {};
    this.style = {};
    this.dataset = {};
    this._listeners = Object.create(null);
    this._textContent = "";
    this.hidden = false;
    this.title = "";
    this.type = "";
    this.id = "";
    /** @type {FakeElement | null} */
    this.parentNode = null;
    this.classList = new FakeClassList(this);
  }

  get className() {
    return [...this._classes].join(" ");
  }
  set className(value) {
    this._classes = new Set(String(value).split(/\s+/).filter(Boolean));
  }

  get textContent() {
    if (this.childNodes.length > 0) {
      return this.childNodes.map((node) => node.textContent).join("");
    }
    return this._textContent;
  }
  set textContent(value) {
    this._textContent = value == null ? "" : String(value);
    this.children = [];
    this.childNodes = [];
  }

  /** @param {FakeElement | FakeText | string} node */
  appendChild(node) {
    const child = typeof node === "string" ? new FakeText(node) : node;
    child.parentNode = this;
    this.childNodes.push(child);
    if (child.nodeType === 1) this.children.push(/** @type {FakeElement} */ (child));
    return child;
  }
  /** @param {Array<FakeElement | FakeText | string>} nodes */
  append(...nodes) {
    for (const node of nodes) this.appendChild(node);
  }

  /** @param {string} type @param {Function} fn */
  addEventListener(type, fn) {
    (this._listeners[type] ||= []).push(fn);
  }
  /** @param {string} type @param {Function} fn */
  removeEventListener(type, fn) {
    const list = this._listeners[type];
    if (!list) return;
    const index = list.indexOf(fn);
    if (index >= 0) list.splice(index, 1);
  }
  /** @param {{ type: string }} event */
  dispatchEvent(event) {
    event.target ||= this;
    event.currentTarget = this;
    for (const fn of this._listeners[event.type] || []) fn.call(this, event);
    return true;
  }
  click() {
    this.dispatchEvent({ type: "click" });
  }

  setAttribute(name, value) {
    this.attributes[name] = String(value);
    if (name === "id") this.id = String(value);
  }
  getAttribute(name) {
    return Object.prototype.hasOwnProperty.call(this.attributes, name)
      ? this.attributes[name]
      : null;
  }
  hasAttribute(name) {
    return Object.prototype.hasOwnProperty.call(this.attributes, name);
  }
  removeAttribute(name) {
    delete this.attributes[name];
  }

  /** @param {string} selector */
  querySelector(selector) {
    return collectDescendants(this).find((el) => matchesSimple(el, selector)) || null;
  }
  /** @param {string} selector */
  querySelectorAll(selector) {
    return collectDescendants(this).filter((el) => matchesSimple(el, selector));
  }

  remove() {
    if (!this.parentNode) return;
    const parent = this.parentNode;
    const childIndex = parent.children.indexOf(this);
    if (childIndex >= 0) parent.children.splice(childIndex, 1);
    const nodeIndex = parent.childNodes.indexOf(this);
    if (nodeIndex >= 0) parent.childNodes.splice(nodeIndex, 1);
    this.parentNode = null;
  }
}

/** @param {FakeElement} root @returns {FakeElement[]} */
function collectDescendants(root) {
  /** @type {FakeElement[]} */
  const out = [];
  for (const child of root.children) {
    out.push(child);
    out.push(...collectDescendants(child));
  }
  return out;
}

/** Minimal `.class`, `#id`, `tag` matcher used by the tests.
 * @param {FakeElement} el @param {string} selector
 */
function matchesSimple(el, selector) {
  const s = selector.trim();
  if (s.startsWith(".")) return el._classes.has(s.slice(1));
  if (s.startsWith("#")) return el.id === s.slice(1);
  return el.tagName === s.toUpperCase();
}

class FakeDocument {
  constructor() {
    this.body = new FakeElement("body");
  }
  /** @param {string} tag */
  createElement(tag) {
    return new FakeElement(tag);
  }
  /** @param {string} text */
  createTextNode(text) {
    return new FakeText(text);
  }
}

/** In-memory Storage stand-in. */
function makeStorage() {
  /** @type {Map<string, string>} */
  const map = new Map();
  return {
    getItem: (key) => (map.has(key) ? /** @type {string} */ (map.get(key)) : null),
    setItem: (key, value) => void map.set(key, String(value)),
    removeItem: (key) => void map.delete(key),
    _map: map,
  };
}

/** Build a fresh panel backed by the fake document.
 * @param {ReturnType<typeof makeStorage>} [storage]
 */
function setupPanel(storage = makeStorage()) {
  resetKvProbePanel();
  const doc = new FakeDocument();
  const container = doc.createElement("div");
  const panel = createKvProbePanel({ document: doc, container, storage });
  return { doc, container, panel, storage };
}

const fullEvent = () => ({
  event_type: "decision",
  session_id: "sess-1",
  ts: 1766226030, // epoch seconds; formatClock must accept it
  probe_ms: 42.6,
  decision: "SPEAK",
  confidence: 0.87,
  probabilities: { w: 0.1, b: 0.2, s: 0.87, i: 0.03, extra_key: 0.5 },
  lcp: {
    lcp: "hello world prefix",
    kept_tokens: 80,
    tail_tokens: 20,
    fully_hit: false,
    n_reused: 80,
    n_decoded: 20,
  },
});

/* ─────────────────────────────── tests ──────────────────────────────────── */

test("standard nested kv_probe envelope renders decision, confidence and W/B/S/I bars", () => {
  const { panel } = setupPanel();

  handleKvProbeMessage({ type: "kv_probe", event: fullEvent() });

  assert.equal(panel.decisionEl.textContent, "SPEAK");
  assert.equal(panel.confidenceEl.textContent, "87%");
  assert.equal(panel.decisionEl.dataset.state, "speak");
  assert.equal(panel.dotEl.dataset.state, "active");

  /** @type {Array<[string, number, string]>} */
  const expected = [
    ["w", 10, "等待 W"],
    ["b", 20, "附和 B"],
    ["s", 87, "发言 S"],
    ["i", 3, "打断 I"],
  ];
  for (const [key, percent, label] of expected) {
    const refs = panel.barEls[key];
    assert.equal(refs.row.hidden, false, `${key} row visible`);
    assert.equal(refs.fill.style.width, `${percent}%`, `${key} fill width`);
    assert.equal(refs.valueEl.textContent, `${percent}%`, `${key} value`);
    assert.equal(refs.row.children[0].textContent, label, `${key} Chinese label`);
    assert.match(refs.row.title, new RegExp(`^${key}=`), `${key} raw title`);
  }

  assert.equal(panel.lcpEl.textContent, "LCP 80%");
  assert.match(panel.lcpEl.title, /kept=80/);
  assert.equal(panel.probeEl.textContent, "probe 43 ms");
  assert.equal(panel.events.length, 1);

  const row = panel.listEl.children[0];
  assert.ok(row, "one event row rendered");
  assert.match(row.textContent, /\d{2}:\d{2}:\d{2}/);
  assert.match(row.textContent, /decision/);
  assert.match(row.textContent, /SPEAK/);
  assert.match(row.textContent, /43 ms/);
  assert.equal(row.classList.contains("is-error"), false);
});

test("accepts flat kv_probe payloads and the kv-probe type alias", () => {
  const { panel } = setupPanel();

  // Flat shell with underscore type.
  handleKvProbeMessage({
    type: "kv_probe",
    event_type: "final_probe",
    ts: 1766226030000, // epoch milliseconds
    decision: "WAIT",
    confidence: 0.4,
    probabilities: { w: 0.4 },
  });
  assert.equal(panel.decisionEl.textContent, "WAIT");
  assert.equal(panel.confidenceEl.textContent, "40%");
  assert.equal(panel.barEls.w.row.hidden, false);
  assert.equal(panel.barEls.w.fill.style.width, "40%");
  for (const key of ["b", "s", "i"]) assert.equal(panel.barEls[key].row.hidden, true);
  assert.equal(panel.events[0].event_type, "final_probe");

  // Nested shell with hyphen type.
  resetKvProbePanel();
  const doc2 = new FakeDocument();
  const panel2 = createKvProbePanel({
    document: doc2,
    container: doc2.createElement("div"),
  });
  handleKvProbeMessage({
    type: "kv-probe",
    event: { event_type: "partial_probe", decision: "B", confidence: 0.92 },
  });
  assert.equal(panel2.decisionEl.textContent, "B");
  assert.equal(panel2.confidenceEl.textContent, "92%");
  assert.equal(panel2.events[0].event_type, "partial_probe");
});

test("extractKvProbeEvent recognizes only supported shells", () => {
  assert.equal(extractKvProbeEvent({ type: "kv_probe", event: { a: 1 } })?.a, 1);
  assert.equal(extractKvProbeEvent({ type: "kv-probe", event: { a: 2 } })?.a, 2);
  assert.equal(extractKvProbeEvent({ type: "kv_probe", decision: "WAIT" })?.decision, "WAIT");
  assert.equal(extractKvProbeEvent({ type: "kv_probe", event_type: "decision" })?.event_type, "decision");
  // Wrong type, empty shell, arrays and primitives are all rejected.
  assert.equal(extractKvProbeEvent({ type: "response.done", event: {} }), null);
  assert.equal(extractKvProbeEvent({ type: "kv_probe" }), null);
  assert.equal(extractKvProbeEvent({ type: "kv-probe", event: null }), null);
  assert.equal(extractKvProbeEvent({ type: "kv_probe", event: "nope" }), null);
  assert.equal(extractKvProbeEvent(null), null);
  assert.equal(extractKvProbeEvent("kv_probe"), null);
  assert.equal(extractKvProbeEvent([{ type: "kv_probe" }]), null);
});

test("missing fields, empty probabilities and malformed messages never throw and show empty state", () => {
  const { panel } = setupPanel();

  const malformed = [
    undefined,
    null,
    "garbage",
    "{broken json",
    42,
    true,
    [],
    {},
    { type: "unrelated" },
    { type: "kv_probe" },
    { type: "kv-probe" },
    { type: "kv_probe", event: null },
    { type: "kv_probe", event: "x" },
    { type: "kv_probe", event: 42 },
    { type: "kv_probe", event: [] },
  ];
  for (const data of malformed) {
    assert.doesNotThrow(() => handleKvProbeMessage(data), `input ${String(data)}`);
  }
  assert.equal(panel.events.length, 0);
  assert.equal(panel.emptyEl.hidden, false, "empty hint visible before data");
  assert.equal(panel.decisionEl.textContent, "—");
  assert.equal(panel.confidenceEl.textContent, "—");
  assert.equal(panel.lcpEl.textContent, "LCP —");
  assert.equal(panel.probeEl.textContent, "probe —");
  for (const key of ["w", "b", "s", "i"]) assert.equal(panel.barEls[key].row.hidden, true);

  // A nested but empty event is still a valid received event: empty state
  // moves to dashes while no bar/metric appears.
  assert.doesNotThrow(() => handleKvProbeMessage({ type: "kv_probe", event: {} }));
  assert.equal(panel.events.length, 1);
  assert.equal(panel.emptyEl.hidden, true);
  assert.equal(panel.decisionEl.textContent, "—");

  // Wrong types / non-finite numbers are ignored without throwing.
  assert.doesNotThrow(() =>
    handleKvProbeMessage({
      type: "kv_probe",
      event: {
        event_type: "decision",
        probabilities: {},
        lcp: null,
        confidence: "high",
        probe_ms: Number.NaN,
        decision: null,
      },
    }),
  );
  assert.equal(panel.events.length, 2);
  assert.equal(panel.confidenceEl.textContent, "—");
  assert.equal(panel.probeEl.textContent, "probe —");

  // Circular payload must not break handling or row-detail serialization.
  const cyclic = { type: "kv_probe" };
  cyclic.event = cyclic;
  assert.doesNotThrow(() => handleKvProbeMessage(cyclic));
  const firstRow = panel.listEl.children[0];
  assert.ok(firstRow);
  assert.doesNotThrow(() => firstRow.click());
  const detail = firstRow.querySelector(".kv-probe-detail");
  assert.ok(detail, "JSON detail element exists");
  assert.equal(detail.hidden, false, "click expands detail");
});

test("keeps at most 20 newest events, expands row detail, and toggles panel collapse with persistence", () => {
  const storage = makeStorage();
  const { panel } = setupPanel(storage);

  for (let i = 0; i < 25; i++) {
    handleKvProbeMessage({
      type: "kv_probe",
      event: { event_type: "decision", decision: "WAIT", probe_ms: 100 + i },
    });
  }

  assert.equal(panel.events.length, 20, "ring capped at 20");
  assert.equal(panel.listEl.children.length, 20, "20 rows rendered");
  // Newest first: i=24 -> 124 ms is the top row; oldest kept is i=5 -> 105 ms.
  assert.match(panel.listEl.children[0].textContent, /124 ms/);
  assert.match(panel.listEl.children[19].textContent, /105 ms/);

  // Row detail expand/collapse.
  const firstRow = panel.listEl.children[0];
  const detail = firstRow.querySelector(".kv-probe-detail");
  assert.ok(detail);
  assert.equal(detail.hidden, true);
  firstRow.click();
  assert.equal(detail.hidden, false);
  assert.match(detail.textContent, /"event_type": "decision"/);
  firstRow.click();
  assert.equal(detail.hidden, true);

  // Panel collapse + persistence through the injected storage.
  assert.equal(panel.root.classList.contains("is-collapsed"), false);
  assert.equal(panel.bodyEl.hidden, false);
  assert.equal(panel.toggleBtn.getAttribute("aria-expanded"), "true");

  panel.toggleBtn.click();
  assert.equal(panel.root.classList.contains("is-collapsed"), true);
  assert.equal(panel.bodyEl.hidden, true);
  assert.equal(panel.toggleBtn.getAttribute("aria-expanded"), "false");
  assert.equal(storage.getItem("s2s.kvProbe.collapsed"), "1");

  panel.toggleBtn.click();
  assert.equal(panel.root.classList.contains("is-collapsed"), false);
  assert.equal(panel.bodyEl.hidden, false);
  assert.equal(storage.getItem("s2s.kvProbe.collapsed"), "0");
});

test("restores collapsed preference from storage on creation", () => {
  const storage = makeStorage();
  storage.setItem("s2s.kvProbe.collapsed", "1");
  const { panel } = setupPanel(storage);
  assert.equal(panel.collapsed, true);
  assert.equal(panel.root.classList.contains("is-collapsed"), true);
  assert.equal(panel.bodyEl.hidden, true);
  assert.equal(panel.toggleBtn.textContent, "▸");
});

test("error events set error dot/row state and expose the message in title", () => {
  const { panel } = setupPanel();
  handleKvProbeMessage({
    type: "kv_probe",
    event: { event_type: "error", error: "probe backend unavailable" },
  });
  assert.equal(panel.dotEl.dataset.state, "error");
  assert.equal(panel.dotEl.title, "probe backend unavailable");
  const row = panel.listEl.children[0];
  assert.equal(row.classList.contains("is-error"), true);
  assert.equal(row.title, "probe backend unavailable");
});

test("LCP falls back to n_reused/n_decoded; confidence falls back to decision probability", () => {
  const { panel } = setupPanel();
  handleKvProbeMessage({
    type: "kv_probe",
    event: {
      event_type: "decision",
      decision: "w",
      probabilities: { w: 0.55 },
      lcp: { n_reused: 30, n_decoded: 10 },
    },
  });
  assert.equal(panel.confidenceEl.textContent, "55%");
  assert.equal(panel.lcpEl.textContent, "LCP 75%");

  // Zero denominator must not produce NaN/Infinity.
  handleKvProbeMessage({
    type: "kv_probe",
    event: { event_type: "final_probe", lcp: { kept_tokens: 0, tail_tokens: 0 } },
  });
  assert.equal(panel.lcpEl.textContent, "LCP —");
});

test("escapeHtml neutralizes markup and decision text never creates elements", () => {
  assert.equal(
    escapeHtml(`<img src=x onerror=alert(1)>`),
    "&lt;img src=x onerror=alert(1)&gt;",
  );
  assert.equal(escapeHtml(`a&b"c'd`), "a&amp;b&quot;c&#39;d");
  assert.equal(escapeHtml(undefined), "");
  assert.equal(escapeHtml(42), "42");

  const { panel } = setupPanel();
  const malicious = `<img src="x" onerror="alert(1)">`;
  handleKvProbeMessage({
    type: "kv_probe",
    event: { decision: malicious, confidence: 0.5 },
  });
  // textContent assignment keeps the raw string as a text node, no IMG child.
  assert.equal(panel.decisionEl.textContent, malicious);
  assert.equal(panel.decisionEl.children.length, 0);
  assert.equal(panel.decisionEl.querySelector("img"), null);
});

test("handler is a safe no-op before any panel exists (no DOM in context)", () => {
  resetKvProbePanel();
  assert.doesNotThrow(() =>
    handleKvProbeMessage({ type: "kv_probe", event: { decision: "WAIT" } }),
  );
});
