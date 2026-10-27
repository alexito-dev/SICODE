"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const { crearEntorno, respuesta } = require("./dom.js");

const ARCHIVO = { id: "f1", filename: "doc.xlsx", uploaded_by: "Ana", uploader_id: 1, is_mine: true, size_kb: 2.5, uploaded_at: "05/01/2024 10:00:00", total_rucs: 2, sheets: [{ name: "H1", ruc_count: 1, headers: ["RUC", "Nombre"] }] };
const HOJA = { file_id: "f1", file_name: "doc.xlsx", name: "H1", ruc_count: 1, headers: ["RUC", "Nombre"], uploader_name: "Ana", is_mine: true };
const COINCIDENCIA = { file_id: "f1", file_name: "doc.xlsx", sheet: "H1", uploader_name: "Ana", rows: [{ RUC: "20100070970", Nombre: "ACME SAC", Monto: "1500.5", Estado: "ACTIVO", Fecha: "05/01/2024" }, { RUC: "20100070970", Nombre: "ACME SAC", Monto: "", Estado: "BAJA" }] };

function entornoOdi(extra = {}) {
  const e = crearEntorno({
    fetch: async (url, init) => {
      e.peticiones.push({ url: String(url), init });
      if (String(url).includes("/odi/api/search")) return respuesta({ results: { "20100070970": [COINCIDENCIA] } });
      if (String(url).includes("/odi/api/data")) return respuesta({ files: [ARCHIVO], all_sheets: [HOJA], total_rucs: 2, current_user_id: 1 });
      if (String(url).includes("/odi/api/export")) return respuesta("contenido", { headers: { "content-disposition": 'attachment; filename="Reporte.xlsx"' } });
      if (String(url).includes("/odi/api/upload")) return respuesta({ success: true, processed_count: 1, files: [ARCHIVO], all_sheets: [HOJA], total_rucs: 2 });
      if (String(url).includes("/odi/api/files/")) return respuesta({ success: true, files: [], all_sheets: [], total_rucs: 0 });
      return respuesta({});
    },
    ...extra,
  });
  return e;
}

test("odi: carga los datos iniciales y pinta contadores y bases", async () => {
  const e = entornoOdi();
  e.cargar("app/static/js/odi.js");
  await e.iniciar();
  await e.vaciarTemporizadores();
  assert.equal(e.evaluar("odiFiles.length"), 1);
  assert.equal(e.documento.getElementById("odiStatFilesVal").textContent, 1);
});

test("odi: clasifica consultas, agrega y exporta", async () => {
  const e = entornoOdi();
  e.cargar("app/static/js/odi.js");
  await e.iniciar();
  e.documento.getElementById("odiRucList").value = "20100070970\n99999999999\nx";
  await e.evaluar("odiClassifyList()");
  assert.equal(e.documento.getElementById("odiResultsStats").textContent, "1 de 3 encontrados");
  assert.equal(e.evaluar("odiLastResults.length"), 3);
  assert.match(e.documento.getElementById("odiResultsTable").innerHTML, /ACME SAC/);
  e.evaluar("odiFilterResultCards('acme')");
  e.evaluar("odiFilterResultCards('')");
  e.evaluar("odiToggleOnlyData(document.getElementById('odiOnlyData'))");
  const descargas = [];
  e.sandbox.URL = Object.assign(function () {}, { createObjectURL: () => "blob:x", revokeObjectURL() {} });
  const original = e.documento.createElement;
  e.documento.createElement = (tag) => { const el = original(tag); el.click = () => descargas.push(el.download); return el; };
  await e.evaluar("odiExportResults('excel')");
  await e.evaluar("odiExportResults('pdf')");
  assert.ok(descargas.length >= 1);
});

test("odi: alcance, bases activas y gestor", async () => {
  const e = entornoOdi();
  e.cargar("app/static/js/odi.js");
  await e.iniciar();
  e.documento.getElementById("odiRucList").value = "20100070970";
  e.evaluar("odiSetScope('my')");
  e.evaluar("odiSetScope('all')");
  e.evaluar("odiToggleBase('f1')");
  e.evaluar("odiToggleAllActiveBases()");
  e.evaluar("odiToggleAllActiveBases()");
  e.evaluar("odiOpenManageModal()");
  e.evaluar("odiSetManageFilter('mine')");
  e.evaluar("odiSetManageFilter('all')");
  e.evaluar("odiRenderManageList()");
  e.evaluar("odiFilterSheets('H1')");
  e.evaluar("odiCloseManageModal()");
  e.evaluar("odiClearRucs()");
  assert.equal(e.evaluar("odiActiveScope"), "all");
});

test("odi: valida y sube archivos", async () => {
  const e = entornoOdi();
  e.cargar("app/static/js/odi.js");
  await e.iniciar();
  const mk = (n, size) => ({ name: n, size });
  const avisos = [];
  e.sandbox.showToast = (m, t) => avisos.push(`${t}:${m}`);
  e.evaluar("odiHandleFiles([])");
  e.evaluar("odiHandleFiles")([mk("a.txt", 10)]);
  e.evaluar("odiHandleFiles")([mk("b.xlsx", 0)]);
  e.evaluar("odiHandleFiles")([mk("c.xlsx", 30 * 1024 * 1024)]);
  assert.ok(avisos.length >= 3);
  e.evaluar("odiHandleFiles")([mk("ok.xlsx", 2048), mk("mal.pdf", 5)]);
  assert.equal(e.evaluar("odiPendingUploadFiles.length"), 1);
  await e.evaluar("odiExecuteUpload()");
  assert.ok(e.peticiones.some((p) => p.url.includes("/odi/api/upload")));
  e.evaluar("odiCancelConfirmModal()");
  e.evaluar("odiCloseSuccessModal()");
  e.evaluar("odiOpenUploadModal()");
  e.evaluar("odiCloseUploadModal()");
});

test("odi: respuestas de subida con error y sesión vencida", async () => {
  for (const [cuerpo, opciones] of [[{ success: false, error: "mal" }], [{ success: true, processed_count: 0, warning: "w" }], [{}, { ok: false, status: 401 }], [{}, { ok: false, status: 500 }], ["<html>", { headers: { "content-type": "text/html" } }]]) {
    const e = crearEntorno({ fetch: async () => respuesta(cuerpo, opciones) });
    e.cargar("app/static/js/odi.js");
    await e.iniciar();
    e.evaluar("odiPendingUploadFiles = [new File(['x'], 'a.xlsx')]");
    await e.evaluar("odiExecuteUpload()");
    await e.vaciarTemporizadores();
  }
});

test("odi: borra una base y funciones auxiliares", async () => {
  const e = entornoOdi();
  e.cargar("app/static/js/odi.js");
  await e.iniciar();
  await e.evaluar("odiDeleteFile('f1', 'doc.xlsx')");
  assert.equal(e.evaluar("odiEsc('<b>&\"')"), "&lt;b&gt;&amp;&quot;");
  assert.equal(e.evaluar("odiFmtMoney(1500.5)").includes("1"), true);
  assert.equal(e.evaluar("odiIsEmptyVal('')"), true);
  assert.equal(e.evaluar("odiNormKey(' Nombre ')"), "nombre");
  e.evaluar("odiStatusTone('ACTIVO')");
  e.evaluar("odiStatusTone('BAJA')");
});
