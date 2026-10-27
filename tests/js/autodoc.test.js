"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const { crearEntorno, respuesta } = require("./dom.js");

const CAMPOS = ["numero_esquela", "ciudad", "fecha", "nombre", "ruc", "domicilio", "expediente", "fecha_ref", "firmante_nombre"].map((key) => ({
  key,
  label: key,
  type: key === "fecha" || key === "fecha_ref" ? "date" : key === "firmante_nombre" ? "select" : "text",
  options: ["Ana", "Luis"],
}));

function entorno(opciones = {}) {
  const e = crearEntorno({
    fetch: async (url, init) => {
      e.peticiones.push({ url: String(url), init });
      const u = String(url);
      if (opciones.caido) throw new Error("sin red");
      if (u.endsWith("/templates")) return respuesta([{ name: "Esquela_Generica.docx" }, { name: "Carta_Inductiva_2024.docx" }]);
      if (u.includes("/schema")) return respuesta({ fields: CAMPOS });
      if (u.includes("/ruc/")) return respuesta(opciones.ruc || { success: true, nombre: "EMPRESA X", domicilio: "AV. 1", ciudad: "LIMA" });
      if (u.endsWith("/generate")) return respuesta("%PDF-1.4", { ok: opciones.generarOk !== false });
      return respuesta({});
    },
  });
  return e;
}

test("autodoc: lista plantillas y arma el formulario", async () => {
  const e = entorno();
  e.cargar("app/static/js/autodoc.js");
  await e.iniciar();
  const app = e.evaluar("app");
  assert.equal(app.templates.length, 2);
  app.selectDocument("Esquela");
  await app.selectTemplate(app.templates[0]);
  assert.ok(e.peticiones.some((p) => p.url.includes("/schema")));
  app.goToStep(1);
  app.goToStep(3);
});

test("autodoc: valida campos, completa el RUC y genera la vista previa", async () => {
  const e = entorno();
  e.cargar("app/static/js/autodoc.js");
  await e.iniciar();
  const app = e.evaluar("app");
  await app.selectTemplate(app.templates[0]);
  app.setFieldValue("nombre", "ACME");
  assert.equal(app.state.formData.nombre, "ACME");
  app.handleInput("ruc", "20100070970");
  await new Promise((r) => setImmediate(r));
  await app.lookupRUC("20100070970");
  assert.equal(app.state.formData.nombre, "EMPRESA X");
  await app.lookupRUC("123");
  for (const [k, v] of [["ruc", "abc"], ["ruc", "20100070970"], ["fecha", "2024-01-05"], ["nombre", ""], ["numero_esquela", "ESQ-1"]]) {
    app.validateField(k, v);
    app.handleInput(k, v);
  }
  e.sandbox.URL = Object.assign(function () {}, { createObjectURL: () => "blob:x", revokeObjectURL() {} });
  await app.generatePreview();
  assert.match(e.documento.querySelector(".preview-canvas").innerHTML, /iframe/);
  await e.vaciarTemporizadores();
});

test("autodoc: usa datos locales si el servidor no responde", async () => {
  const e = entorno({ caido: true });
  e.cargar("app/static/js/autodoc.js");
  await e.iniciar();
  const app = e.evaluar("app");
  assert.equal(app.templates.length, 2);
  const schema = await app.fetchSchema("x.docx");
  assert.ok(schema.length >= 3);
  await app.lookupRUC("20600000001");
  assert.ok(app.state.formData.nombre);
  await app.generatePreview();
});

test("autodoc: descarga el PDF solo con los campos completos", async () => {
  const e = entorno();
  const avisos = [];
  e.cargar("app/static/js/autodoc.js");
  e.sandbox.showToast = (m, t) => avisos.push(`${t}:${m}`);
  await e.iniciar();
  const app = e.evaluar("app");
  e.sandbox.URL = Object.assign(function () {}, { createObjectURL: () => "blob:x", revokeObjectURL() {} });
  await app.selectTemplate(app.templates[0]);
  await app.downloadPDF();
  CAMPOS.forEach((c) => app.setFieldValue(c.key, "valor"));
  await app.downloadPDF();
  assert.ok(avisos.length >= 1);
});
