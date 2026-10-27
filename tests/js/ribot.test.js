"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const { crearEntorno, respuesta } = require("./dom.js");

const MODELOS = { status: "success", models: [{ filename: "MODELO A.docx", name: "MODELO A", size: 2048 }, { filename: "MODELO B.docx", name: "MODELO B", size: 4096 }] };

function entorno(resultado) {
  const e = crearEntorno({
    fetch: async (url, init) => {
      e.peticiones.push({ url: String(url), init });
      if (String(url).includes("/ribot/api/models")) return respuesta(MODELOS);
      if (String(url).includes("/ribot/api/process-upload")) return respuesta(resultado, { ok: resultado.status === "success" });
      if (String(url).includes("/ribot/api/open-templates-folder")) return respuesta({ status: "success" });
      return respuesta({});
    },
  });
  return e;
}

const PDF = (n) => ({ name: n, size: 1024 * 1024 + 5, type: "application/pdf" });

test("ribot: carga los modelos y muestra la cuadrícula", async () => {
  const e = entorno({ status: "success" });
  e.cargar("app/static/js/ribot.js");
  await e.iniciar();
  assert.ok(e.peticiones.some((p) => p.url.includes("/ribot/api/models")));
  const cuadricula = e.documento.getElementById("ribotModelsGrid");
  assert.equal(cuadricula.children.length, 2);
  assert.match(cuadricula.children[0].innerHTML, /MODELO A/);
  cuadricula.children[1].disparar("click");
  assert.equal(e.documento.getElementById("ribotModelsGrid").children.length, 2);
});

test("ribot: agrega PDFs, alterna la redacción y los quita", async () => {
  const e = entorno({ status: "success" });
  e.cargar("app/static/js/ribot.js");
  await e.iniciar();
  const entrada = e.documento.getElementById("ribotFileInput");
  entrada.files = [PDF("uno.pdf"), PDF("dos.pdf"), { name: "nota.txt", size: 1, type: "text/plain" }];
  entrada.disparar("change", { target: entrada });
  assert.match(e.documento.getElementById("ribotFileList").innerHTML + e.documento.getElementById("ribotQueueCount").textContent, /\S/);
  const alterna = e.documento.getElementById("ribotEvalToggle");
  alterna.checked = true;
  alterna.disparar("change");
  e.documento.getElementById("ribotEvalText").value = "Texto general";
  e.documento.getElementById("ribotEvalText").disparar("input");
  e.documento.getElementById("ribotEvalClear").disparar("click");
  alterna.checked = false;
  alterna.disparar("change");
  const zona = e.documento.getElementById("ribotDropzone");
  zona.disparar("dragover");
  zona.disparar("dragleave");
  zona.disparar("drop", { dataTransfer: { files: [PDF("tres.pdf")] } });
  zona.disparar("click");
  e.documento.getElementById("ribotAdvancedToggle").disparar("click");
  e.documento.getElementById("ribotAdvancedToggle").disparar("click");
  await e.documento.getElementById("ribotSyncModelsBtn").disparar("click");
  await e.documento.getElementById("ribotOpenFolderBtn").disparar("click");
  e.sandbox.ribotClearAllFiles();
});

test("ribot: procesa y muestra el resultado individual y masivo", async () => {
  for (const resultado of [
    { status: "success", type: "single", filename: "a.docx", download_url: "/d/a.docx", count: 1, avisos: ["aviso 1"], saved_locally: true, physical_path: "C:\\salida" },
    { status: "success", type: "massive", filename: "z.zip", download_url: "/d/z.zip", count: 2, avisos: [], saved_locally: false },
  ]) {
    const e = entorno(resultado);
    const avisos = [];
    e.cargar("app/static/js/ribot.js");
    e.sandbox.showToast = (m, t) => avisos.push(`${t}:${m}`);
    await e.iniciar();
    const entrada = e.documento.getElementById("ribotFileInput");
    entrada.files = [PDF("uno.pdf")];
    entrada.disparar("change", { target: entrada });
    e.documento.getElementById("ribotEvalToggle").checked = true;
    e.documento.getElementById("ribotEvalText").value = "texto";
    e.documento.getElementById("ribotDestPath").value = "C:\\destino";
    await e.sandbox.ribotProcessFiles();
    assert.equal(e.documento.getElementById("ribotResultCard").style.display, "block");
    assert.ok(avisos.length >= 1);
    assert.ok(e.peticiones.some((p) => p.url.includes("process-upload")));
    e.sandbox.ribotResetResults();
  }
});

test("ribot: errores del servidor se informan", async () => {
  const e = entorno({ status: "error", message: "falló" });
  const avisos = [];
  e.cargar("app/static/js/ribot.js");
  e.sandbox.showToast = (m, t) => avisos.push(`${t}:${m}`);
  await e.iniciar();
  const entrada = e.documento.getElementById("ribotFileInput");
  entrada.files = [PDF("uno.pdf")];
  entrada.disparar("change", { target: entrada });
  await e.sandbox.ribotProcessFiles();
  assert.ok(avisos.some((a) => a.startsWith("error")));
  await e.sandbox.ribotProcessFiles();
});
