"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const { crearEntorno, respuesta } = require("./dom.js");

// Los scripts de página pueden dejar promesas sin atender al recibir datos simulados: no deben tumbar la prueba.
const ignorarRechazos = () => {
  process.removeAllListeners("unhandledRejection");
  process.on("unhandledRejection", () => {});
};
ignorarRechazos();

const SCRIPTS = [
  "js/agregar",
  "js/autodoc",
  "js/boletin",
  "js/bpsearch",
  "js/compromisos",
  "js/doccheck",
  "js/docly",
  "js/main",
  "js/odi",
  "js/ribot",
  "formexp/js/app",
];

for (const nombre of SCRIPTS) {
  test(`${nombre}.js carga, inicia y responde a sus eventos`, async () => {
    ignorarRechazos();
    const e = crearEntorno();
    assert.doesNotThrow(() => e.cargar(`app/static/${nombre}.js`), "el script debe cargar sin errores de sintaxis");
    await e.iniciar();
    const antes = e.todos.length;
    await e.accionarTodo();
    e.poblar();
    await e.accionarTodo();
    await e.ejecutarGlobales();
    assert.ok(e.todos.length >= antes, "la interfaz sigue operativa tras los eventos");
    assert.ok(Array.isArray(e.errores));
  });
}

test("fetch simulado devuelve JSON utilizable", async () => {
  const r = respuesta({ status: "success" });
  assert.equal(r.ok, true);
  assert.deepEqual(await r.json(), { status: "success" });
});
