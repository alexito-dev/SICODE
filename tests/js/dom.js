"use strict";
/**
 * Entorno de navegador mínimo para probar los scripts de app/static/js sin dependencias externas.
 * Los elementos son permisivos: cualquier consulta devuelve un elemento utilizable.
 */
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");

const RAIZ = path.resolve(__dirname, "..", "..");

class ClassList {
  constructor(el) {
    this.el = el;
    this.set = new Set();
  }
  _sync() {
    this.el._className = [...this.set].join(" ");
  }
  add(...c) {
    c.forEach((x) => x && this.set.add(x));
    this._sync();
  }
  remove(...c) {
    c.forEach((x) => this.set.delete(x));
    this._sync();
  }
  toggle(c, force) {
    const on = force === undefined ? !this.set.has(c) : !!force;
    on ? this.set.add(c) : this.set.delete(c);
    this._sync();
    return on;
  }
  contains(c) {
    return this.set.has(c);
  }
  replace(a, b) {
    this.set.delete(a);
    this.set.add(b);
    this._sync();
  }
  get length() {
    return this.set.size;
  }
}

const todos = [];
let contextoActivo = null;

/** Ejecuta fn dentro del contexto con un tiempo máximo, para cortar bucles infinitos de un manejador. */
function conLimite(fn, args, ms = 1500) {
  if (!contextoActivo) return fn(...args);
  contextoActivo.__f = fn;
  contextoActivo.__a = args;
  return new vm.Script("__f(...__a)").runInContext(contextoActivo, { timeout: ms });
}

class Elemento {
  constructor(tag = "div", id = "") {
    this.tagName = String(tag).toUpperCase();
    this.id = id;
    this._className = "";
    this.classList = new ClassList(this);
    this.style = new Proxy({}, { get: (t, k) => (k in t ? t[k] : k === "setProperty" ? (p, v) => (t[p] = v) : k === "removeProperty" ? () => "" : ""), set: (t, k, v) => ((t[k] = v), true) });
    this.dataset = {};
    this.children = [];
    this.childNodes = this.children;
    this.attributes = {};
    this._h = {};
    this._q = {};
    this.parentNode = null;
    this.parentElement = null;
    this.value = "";
    this.checked = false;
    this.disabled = false;
    this.hidden = false;
    this.files = [];
    this.href = "";
    this.src = "";
    this.download = "";
    this.type = "";
    this.name = "";
    this.placeholder = "";
    this.textContent = "";
    this._innerHTML = "";
    this.scrollTop = 0;
    this.scrollHeight = 100;
    this.clientHeight = 50;
    this.offsetWidth = 100;
    this.offsetHeight = 50;
    this.options = [];
    this.selectedIndex = 0;
    this.length = 0;
    if (todos.length < 20000) todos.push(this);
  }
  get className() {
    return this._className;
  }
  set className(v) {
    this._className = String(v);
    this.classList.set = new Set(this._className.split(/\s+/).filter(Boolean));
  }
  get innerHTML() {
    return this._innerHTML;
  }
  set innerHTML(v) {
    this._innerHTML = String(v);
    this.children.length = 0;
  }
  get innerText() {
    return this.textContent;
  }
  set innerText(v) {
    this.textContent = v;
  }
  get outerHTML() {
    return `<${this.tagName.toLowerCase()}>${this._innerHTML}</${this.tagName.toLowerCase()}>`;
  }
  get firstChild() {
    return this.children[0] || null;
  }
  get lastChild() {
    return this.children[this.children.length - 1] || null;
  }
  get nextSibling() {
    return null;
  }
  get previousSibling() {
    return null;
  }
  get nextElementSibling() {
    return null;
  }
  addEventListener(tipo, fn) {
    (this._h[tipo] = this._h[tipo] || []).push(fn);
  }
  removeEventListener(tipo, fn) {
    this._h[tipo] = (this._h[tipo] || []).filter((f) => f !== fn);
  }
  dispatchEvent(ev) {
    this.disparar(ev.type, ev);
    return true;
  }
  disparar(tipo, ev) {
    const evento = Object.assign(eventoFalso(tipo, this), ev || {});
    const resultados = [];
    const llamar = (f) => {
      try {
        resultados.push(conLimite(f.bind(this), [evento]));
      } catch (e) {
        resultados.push(Promise.reject(e));
      }
    };
    (this._h[tipo] || []).slice().forEach(llamar);
    const directo = this["on" + tipo];
    if (typeof directo === "function") llamar(directo);
    return Promise.allSettled(resultados);
  }
  click() {
    this.disparar("click");
  }
  focus() {}
  blur() {}
  select() {}
  scrollIntoView() {}
  scrollTo() {}
  setSelectionRange() {}
  setPointerCapture() {}
  showModal() {}
  close() {}
  getBoundingClientRect() {
    return { left: 0, top: 0, right: 100, bottom: 50, width: 100, height: 50, x: 0, y: 0 };
  }
  getContext() {
    return new Proxy({}, { get: (t, k) => (k === "canvas" ? this : k === "measureText" ? () => ({ width: 10 }) : () => undefined), set: () => true });
  }
  toDataURL() {
    return "data:image/png;base64,AAAA";
  }
  appendChild(h) {
    this.children.push(h);
    h.parentNode = this;
    h.parentElement = this;
    return h;
  }
  append(...hs) {
    hs.forEach((h) => (typeof h === "string" ? (this._innerHTML += h) : this.appendChild(h)));
  }
  prepend(h) {
    this.children.unshift(h);
  }
  insertBefore(h) {
    return this.appendChild(h);
  }
  insertAdjacentHTML(_pos, html) {
    this._innerHTML += html;
  }
  replaceChildren() {
    this.children.length = 0;
  }
  removeChild(h) {
    const i = this.children.indexOf(h);
    if (i >= 0) this.children.splice(i, 1);
    return h;
  }
  remove() {
    if (this.parentNode) this.parentNode.removeChild(this);
  }
  contains(o) {
    return o === this || this.children.includes(o);
  }
  cloneNode() {
    return new Elemento(this.tagName);
  }
  closest() {
    return this;
  }
  matches() {
    return true;
  }
  setAttribute(k, v) {
    this.attributes[k] = String(v);
    if (k === "id") this.id = String(v);
    if (k === "class") this.className = v;
  }
  getAttribute(k) {
    return k in this.attributes ? this.attributes[k] : null;
  }
  hasAttribute(k) {
    return k in this.attributes;
  }
  removeAttribute(k) {
    delete this.attributes[k];
  }
  querySelector(sel) {
    return (this._q[sel] = this._q[sel] || new Elemento("div"));
  }
  querySelectorAll(sel) {
    const lista = [this.querySelector(sel)];
    lista.item = (i) => lista[i];
    return lista;
  }
  getElementsByClassName(c) {
    return this.querySelectorAll("." + c);
  }
  getElementsByTagName(t) {
    return this.querySelectorAll(t);
  }
}

function eventoFalso(tipo, objetivo) {
  const archivos = [];
  return {
    type: tipo,
    target: objetivo,
    currentTarget: objetivo,
    key: "Enter",
    code: "Enter",
    ctrlKey: false,
    shiftKey: false,
    metaKey: false,
    altKey: false,
    button: 0,
    clientX: 10,
    clientY: 10,
    pageX: 10,
    pageY: 10,
    offsetX: 5,
    offsetY: 5,
    deltaY: 1,
    detail: 1,
    pointerId: 1,
    touches: [{ clientX: 1, clientY: 1 }],
    dataTransfer: { files: archivos, items: [], types: [], setData() {}, getData: () => "", dropEffect: "", effectAllowed: "" },
    clipboardData: { items: [], getData: () => "" },
    preventDefault() {},
    stopPropagation() {},
    stopImmediatePropagation() {},
  };
}

function respuesta(cuerpo = {}, opciones = {}) {
  const texto = typeof cuerpo === "string" ? cuerpo : JSON.stringify(cuerpo);
  const flujo = {
    getReader() {
      let hecho = false;
      return {
        read: async () => (hecho ? { done: true } : ((hecho = true), { done: false, value: new TextEncoder().encode(opciones.stream || "") })),
        cancel: async () => {},
      };
    },
  };
  return {
    ok: opciones.ok !== false,
    status: opciones.status || 200,
    redirected: false,
    url: "http://localhost/",
    headers: { get: (k) => (opciones.headers || { "content-type": "application/json" })[String(k).toLowerCase()] || null },
    json: async () => (typeof cuerpo === "string" ? JSON.parse(cuerpo) : cuerpo),
    text: async () => texto,
    blob: async () => new Blob([texto]),
    arrayBuffer: async () => new TextEncoder().encode(texto).buffer,
    body: flujo,
    clone() {
      return respuesta(cuerpo, opciones);
    },
  };
}

function CARGA_TIPICA() {
  const fila = { id: 1, name: "doc.pdf", nombre: "doc", ruc: "20100070970", fecha: "2024-01-05", titulo: "BO20240105", archivo: "doc.pdf", filename: "doc.pdf", file_name: "doc.pdf", url: "http://localhost/x", url_online: "http://localhost/x", veces: 2, paginas: [1, 2], total: 3, estado: "Pendiente", resultado: "Contestó", monto_compromiso: 10, fecha_compromiso: "2024-01-05", proxima_llamada: "2024-01-06", total_rucs: 2, is_mine: true, uploader_id: 1, size_kb: 1, uploaded_at: "2024-01-05", sheets: [{ name: "H1", ruc_count: 1, headers: ["RUC"] }], ruc_map: { "20100070970": [{ sheet: "H1", file_id: "f1", file_name: "doc.xlsx", rows: [{ RUC: "20100070970" }] }] } };
  return { status: "success", success: true, ok: true, message: "ok", count: 1, total: 1, processed_count: 1, total_rucs: 2, data: [fila], files: [fila], sheets: fila.sheets, ruc_map: fila.ruc_map, folders: [{ name: "a", path: "a" }], current: "", results: [fila], resultados: [fila], pdfs: [fila], records: [fila], proyectos: [fila], resumen: {}, summary: {}, models: [{ filename: "m.docx", name: "m" }], avisos: [], fields: {}, raw_text: "", processed_images: [], file: "AAAA", record: { "N° Registro": 1 }, download_url: "/x" };
}

function permisivo(nombre) {
  const f = function () {
    return permisivo(nombre);
  };
  return new Proxy(f, {
    get: (t, k) => (k === "then" ? undefined : k === Symbol.toPrimitive ? () => 0 : k === "length" ? 0 : permisivo(`${nombre}.${String(k)}`)),
    apply: () => permisivo(nombre),
    construct: () => permisivo(nombre),
  });
}

/**
 * Crea el entorno y devuelve utilidades para cargar scripts y manejar eventos.
 * @param {{html?: string, fetch?: Function, bodyIds?: string[]}} opts
 */
function crearEntorno(opts = {}) {
  todos.length = 0;
  const registro = new Map();
  const eventosDoc = {};
  const pendientes = [];
  const peticiones = [];

  const documento = new Elemento("html");
  documento.body = new Elemento("body");
  documento.head = new Elemento("head");
  documento.documentElement = new Elemento("html");
  documento.readyState = "loading";
  documento.cookie = "";
  documento.title = "";
  documento.getElementById = (id) => {
    if (!registro.has(id)) registro.set(id, new Elemento("div", id));
    return registro.get(id);
  };
  documento.createElement = (tag) => new Elemento(tag);
  documento.createElementNS = (_ns, tag) => new Elemento(tag);
  documento.createTextNode = (t) => Object.assign(new Elemento("#text"), { textContent: String(t) });
  documento.createDocumentFragment = () => new Elemento("fragment");
  documento.createRange = () => ({ selectNodeContents() {}, setStart() {}, setEnd() {}, getBoundingClientRect: () => ({}) });
  documento.execCommand = () => true;
  documento.addEventListener = (tipo, fn) => (eventosDoc[tipo] = eventosDoc[tipo] || []).push(fn);
  documento.removeEventListener = () => {};
  documento.querySelector = Elemento.prototype.querySelector;
  documento.querySelectorAll = Elemento.prototype.querySelectorAll;
  documento._q = {};
  documento.activeElement = documento.body;
  (opts.bodyIds || []).forEach((id) => documento.getElementById(id));

  const almacen = () => {
    const d = {};
    return { getItem: (k) => (k in d ? d[k] : null), setItem: (k, v) => (d[k] = String(v)), removeItem: (k) => delete d[k], clear: () => Object.keys(d).forEach((k) => delete d[k]) };
  };

  const eventosVentana = {};
  const sandbox = {
    document: documento,
    console: { log() {}, warn() {}, error() {}, info() {}, debug() {} },
    localStorage: almacen(),
    sessionStorage: almacen(),
    navigator: { clipboard: { writeText: async () => {}, readText: async () => "" }, userAgent: "node", language: "es", platform: "test" },
    location: { href: "http://localhost/", origin: "http://localhost", pathname: "/", search: "", hash: "", reload() {}, assign() {}, replace() {} },
    history: { pushState() {}, replaceState() {} },
    fetch: opts.fetch || (async (url, init) => {
      peticiones.push({ url: String(url), init });
      return respuesta(CARGA_TIPICA());
    }),
    alert() {},
    confirm: () => true,
    prompt: () => "",
    URL,
    URLSearchParams,
    Blob,
    File: typeof File !== "undefined" ? File : class {},
    FormData: typeof FormData !== "undefined" ? FormData : class { append() {} },
    TextEncoder,
    TextDecoder,
    Promise,
    Date,
    JSON,
    Math,
    Array,
    Object,
    String,
    Number,
    Boolean,
    RegExp,
    Map,
    Set,
    WeakMap,
    Error,
    Intl,
    parseInt,
    parseFloat,
    isNaN,
    encodeURIComponent,
    decodeURIComponent,
    btoa: (s) => Buffer.from(String(s), "binary").toString("base64"),
    atob: (s) => Buffer.from(String(s), "base64").toString("binary"),
    crypto: { getRandomValues: (a) => (a.fill(7), a), randomUUID: () => "00000000-0000-4000-8000-000000000000" },
    performance: { now: () => Date.now() },
    setTimeout: (fn, _ms, ...a) => (pendientes.push(() => fn(...a)), pendientes.length),
    setInterval: () => 0,
    clearTimeout() {},
    clearInterval() {},
    requestAnimationFrame: (fn) => (pendientes.push(() => fn(0)), 1),
    cancelAnimationFrame() {},
    getComputedStyle: () => new Proxy({}, { get: () => "" }),
    matchMedia: () => ({ matches: false, addEventListener() {}, addListener() {} }),
    ResizeObserver: class { observe() {} disconnect() {} },
    IntersectionObserver: class { observe() {} disconnect() {} },
    MutationObserver: class { observe() {} disconnect() {} },
    FileReader: class { readAsDataURL() { this.result = "data:text/plain;base64,AAAA"; this.onload && this.onload({ target: this }); } readAsText() { this.result = ""; this.onload && this.onload({ target: this }); } readAsArrayBuffer() { this.result = new ArrayBuffer(8); this.onload && this.onload({ target: this }); } },
    Image: class { constructor() { this.width = 10; this.height = 10; } set src(v) { this._s = v; this.onload && this.onload(); } get src() { return this._s; } },
    EventSource: class { constructor() { this.readyState = 0; } close() {} addEventListener() {} },
    XMLHttpRequest: class { open() {} send() {} setRequestHeader() {} },
    WebSocket: class { send() {} close() {} },
    CustomEvent: class { constructor(t, o) { this.type = t; this.detail = o && o.detail; } },
    Event: class { constructor(t) { this.type = t; } preventDefault() {} },
    KeyboardEvent: class { constructor(t, o) { this.type = t; Object.assign(this, o); } },
    MouseEvent: class { constructor(t, o) { this.type = t; Object.assign(this, o); } },
    DragEvent: class { constructor(t) { this.type = t; } },
    // librerías de terceros (se cargan por CDN en la página)
    lucide: { createIcons() {}, icons: {} },
    XLSX: permisivo("XLSX"),
    jspdf: permisivo("jspdf"),
    pdfjsLib: permisivo("pdfjsLib"),
    Chart: permisivo("Chart"),
    html2canvas: permisivo("html2canvas"),
    JSZip: permisivo("JSZip"),
    bootstrap: permisivo("bootstrap"),
    Swal: permisivo("Swal"),
  };
  sandbox.window = sandbox;
  sandbox.self = sandbox;
  sandbox.globalThis = sandbox;
  sandbox.top = sandbox;
  sandbox.parent = sandbox;
  sandbox.addEventListener = (tipo, fn) => (eventosVentana[tipo] = eventosVentana[tipo] || []).push(fn);
  sandbox.removeEventListener = () => {};
  sandbox.dispatchEvent = () => true;
  sandbox.open = () => new Elemento("window");
  sandbox.print = () => {};
  sandbox.innerWidth = 1280;
  sandbox.innerHeight = 800;
  sandbox.scrollTo = () => {};
  sandbox.getSelection = () => ({ removeAllRanges() {}, addRange() {}, toString: () => "" });
  const ctx = vm.createContext(sandbox);
  contextoActivo = ctx;

  const errores = [];

  function cargar(rel) {
    const ruta = path.join(RAIZ, rel);
    const codigo = fs.readFileSync(ruta, "utf8");
    new vm.Script(codigo, { filename: ruta }).runInContext(ctx);
  }

  /** Evalúa código dentro del contexto (para leer o fijar variables de nivel superior del script). */
  function evaluar(codigo) {
    return vm.runInContext(codigo, ctx);
  }

  function intentar(fn, etiqueta) {
    try {
      const r = conLimite(fn, []);
      if (r && typeof r.then === "function") return r.catch((e) => errores.push(`${etiqueta}: ${e && e.message}`));
      return r;
    } catch (e) {
      errores.push(`${etiqueta}: ${e && e.message}`);
      return undefined;
    }
  }

  async function vaciarTemporizadores(rondas = 3) {
    for (let i = 0; i < rondas; i++) {
      const lote = pendientes.splice(0, pendientes.length);
      for (const f of lote) await intentar(() => f(), "temporizador");
      await new Promise((r) => setImmediate(r));
    }
  }

  async function iniciar() {
    documento.readyState = "complete";
    for (const f of eventosDoc.DOMContentLoaded || []) await intentar(() => f(eventoFalso("DOMContentLoaded", documento)), "DOMContentLoaded");
    for (const f of eventosVentana.load || []) await intentar(() => f(eventoFalso("load", sandbox)), "load");
    await new Promise((r) => setImmediate(r));
    await vaciarTemporizadores();
  }

  /** Dispara todos los manejadores registrados en todos los elementos con varios eventos de prueba. */
  async function accionarTodo() {
    const vistos = new Set();
    for (let ronda = 0; ronda < 2; ronda++) {
      for (const el of todos.slice(0, 300)) {
        const tipos = new Set(Object.keys(el._h));
        Object.keys(el).filter((k) => k.startsWith("on") && typeof el[k] === "function").forEach((k) => tipos.add(k.slice(2)));
        for (const tipo of tipos) {
          const clave = el;
          vistos.add(clave);
          const variantes = tipo.startsWith("key") ? ["Enter", "Escape", "ArrowDown", "a"] : [undefined];
          for (const tecla of variantes) await intentar(() => el.disparar(tipo, tecla ? { key: tecla, code: tecla } : undefined), `${el.id || el.tagName}.${tipo}`);
        }
      }
      for (const lista of [eventosDoc, eventosVentana]) {
        for (const tipo of Object.keys(lista)) {
          if (tipo === "DOMContentLoaded" || tipo === "load") continue;
          for (const f of lista[tipo]) await intentar(() => f(eventoFalso(tipo, documento)), `doc.${tipo}`);
        }
      }
      await vaciarTemporizadores();
    }
  }

  /** Rellena los controles con valores plausibles para que los manejadores recorran más ramas. */
  function poblar() {
    for (const el of todos) {
      const clave = `${el.id} ${el.name} ${el.placeholder}`.toLowerCase();
      el.value = /ruc/.test(clave) ? "20100070970" : /fecha|date/.test(clave) ? "2024-01-05" : /monto|numero|num|page|pag/.test(clave) ? "5" : "ley";
      el.checked = true;
      el.files = [Object.assign(new sandbox.File(["x"], "prueba.xlsx"), {})];
      el.options = [{ value: "a", text: "a" }];
    }
  }

  /** Ejecuta las funciones globales públicas del script (window.xxx y funciones declaradas). */
  async function ejecutarGlobales(excluir = []) {
    for (const nombre of Object.keys(sandbox)) {
      if (excluir.includes(nombre)) continue;
      const v = sandbox[nombre];
      if (typeof v === "function" && /^[a-z][A-Za-z0-9_]*$/.test(nombre) && !["alert", "confirm", "prompt", "fetch", "setTimeout", "setInterval", "clearTimeout", "clearInterval", "requestAnimationFrame", "cancelAnimationFrame", "open", "print", "scrollTo", "getSelection", "getComputedStyle", "matchMedia", "addEventListener", "removeEventListener", "dispatchEvent", "btoa", "atob", "parseInt", "parseFloat", "isNaN", "encodeURIComponent", "decodeURIComponent"].includes(nombre)) {
        await intentar(() => v(documento.getElementById("x"), 1, "a"), nombre);
        await intentar(() => v(), nombre + "()");
        await vaciarTemporizadores(1);
      }
    }
  }

  return { ctx, sandbox, documento, cargar, evaluar, iniciar, accionarTodo, poblar, ejecutarGlobales, vaciarTemporizadores, errores, peticiones, respuesta, Elemento, eventosDoc, eventosVentana, eventoFalso, todos };
}

module.exports = { crearEntorno, respuesta, Elemento, eventoFalso };
