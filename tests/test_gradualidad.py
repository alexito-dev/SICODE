"""Gradualidad Art. 176 num. 1: reglas, planos y endpoints."""
import base64
import io
import zipfile
from datetime import date, datetime

import openpyxl
import pandas as pd
import pytest

from app.modulos.gradualidad import processor as gp

CAB = "\t".join(["c"] * 5)


def plano(filas):
    return ("cabecera\n" + "\n".join("\t".join(f) for f in filas) + "\n").encode("latin1")


def cv(ruc, rm, per, tri_aso, mto, exp="0", fnot_rec="", comu="", form="", fnot_comu=""):
    return [ruc, "EMPRESA " + ruc[-1], rm, "05/02/2024", str(per), "6041", "01/05/2024", tri_aso, "", str(mto),
            "Notificado", str(mto), exp, fnot_rec, comu, form, "", fnot_comu, "", ""]


A, B, C = "20111111111", "20222222222", "20333333333"

PLANOS = {
    "consulta_valores.txt": plano([
        cv(A, "RM1", 202403, "010101", 1000, comu="C1", form="0621", fnot_comu="10/06/2024"),  # 98 sin REC
        cv(A, "RM2", 202404, "010101", 1000, comu="C2", form="0621", fnot_comu="10/06/2024"),  # 100
        cv(B, "RM3", 202403, "010101", 500, comu="C3", form="0621", fnot_comu="10/06/2024"),   # 0 NRUS
        cv(A, "RM4", 202405, "030703", 800, exp="123", fnot_rec="07/01/2024", comu="C4", fnot_comu="10/06/2024"),  # 96
        cv(C, "RM5", 202403, "010101", 2000, exp="77", fnot_rec="07/01/2024", comu="C5", form="0621",
           fnot_comu="10/06/2024"),  # 90
        cv(C, "RM6", 202406, "010101", 300),  # sin subsanación ni comunicación -> 0
    ]),
    "subsanacion.txt": plano([
        [A, "202403", "0", "0621", "111", "06/20/2024 10:00:00"],
        [A, "202403", "1", "0621", "112", "06/25/2024 10:00:00"],
        [A, "202404", "0", "0621", "113", "06/01/2024 09:00:00"],
        [B, "202403", "0", "0621", "114", "06/20/2024 09:00:00"],
        [A, "202405", "0", "0709", "115", "08/15/2024 09:00:00"],
        [C, "202403", "0", "0621", "116", "07/05/2024 09:00:00"],
    ]),
    "vencimientos_m.txt": plano([
        ["d", r, "c", "e", "t", p, "15/04/2024", "", "15/04/2024"]
        for r in (A, B, C) for p in ("202403", "202404", "202405", "202406")
    ]),
    "vector_actual.txt": plano([
        [A, "030301", "01/01/2020", "31/12/9999", "ACTIVO", "", "", ""],
        [B, "041101", "01/01/2020", "31/12/9999", "ACTIVO", "", "", ""],
        [C, "031101", "01/01/2020", "31/12/9999", "ACTIVO", "", "", ""],
    ]),
    "cas621_ingresos.txt": plano([
        [A, "N", "0", "0621", "202301", "1", "03/01/2024 10:00:00", "50000", "0", "0", "0", "0", "0", "0", "0", "0"],
        [C, "N", "0", "0621", "202301", "1", "03/01/2024 10:00:00", "0", "0", "0", "0", "0", "0", "0", "0", "200000"],
    ]),
    "pagos_multas.txt": plano([[A, "1662", "999", "01/07/2024", "202403", "6041", "010101", "20"]]),
    "ddp_m.txt": plano([[A, "EMPRESA 1", "JR LIMA 123", "x"]]),
}

CHASKI = pd.DataFrame({"RM": ["RM1", "RM2", "RM3", "RM4", "RM5", "RM6", "RM9"], "expediente": ["E1"] * 7,
                       "asunto": ["A"] * 7, "respuesta": [""] * 7})


def _chaski_bytes():
    buf = io.BytesIO()
    CHASKI.to_excel(buf, index=False)
    return buf.getvalue()


@pytest.fixture(scope="module")
def resultado():
    planos, ignorados = gp.cargar_planos(list(PLANOS.items()))
    assert not ignorados
    return gp.evaluar(CHASKI, planos, fecha_corte=date(2024, 12, 31))


def _por_rm(res):
    return {f["RM"]: f for f in res["filas"]}


def test_dias_habiles():
    assert gp.suma_dias_habiles(date(2024, 7, 1), 7) == date(2024, 7, 10)
    assert gp.suma_dias_habiles(date(2025, 7, 22), 1) == date(2025, 7, 24)  # 23/07 feriado
    assert gp.suma_dias_habiles(date(2024, 7, 5), 1) == date(2024, 7, 8)  # fin de semana
    assert gp.suma_dias_habiles(date(2024, 7, 5), 0) == date(2024, 7, 5)
    assert gp.suma_dias_habiles(None, 3) is None


def test_porcentajes(resultado):
    f = _por_rm(resultado)
    assert f["RM1"]["Gradualidad %"] == 98 and f["RM1"]["Motivo"] == "Sin reclamo"
    assert f["RM2"]["Gradualidad %"] == 100
    assert f["RM3"]["Gradualidad %"] == 0 and "041101" in f["RM3"]["Motivo"]
    assert f["RM4"]["Gradualidad %"] == 96 and f["RM4"]["Norma"] == "RS_355"
    assert f["RM4"]["Formulario"] == "0709"
    assert f["RM5"]["Gradualidad %"] == 90 and f["RM5"]["Régimen"] == "031101"
    assert f["RM6"]["Gradualidad %"] == 0 and "No subsanó" in f["RM6"]["Motivo"]


def test_datos_base(resultado):
    f = _por_rm(resultado)["RM1"]
    assert f["Fecha infracción"] == date(2024, 4, 16)
    assert f["Subs. fecha"] == datetime(2024, 6, 20, 10, 0)  # primera presentación
    assert f["Ingreso CAS"] == 50000
    assert f["19 UIT"] == 19 * 4950 and f["150 UIT"] == 150 * 4950
    assert f["Deuda con gradualidad"] == 20
    assert f["Monto pagado"] == 20 and f["Dirección"] == "JR LIMA 123"
    assert _por_rm(resultado)["RM4"]["7mo día hábil"] == date(2024, 7, 10)


def test_alertas_y_no_evaluadas(resultado):
    f = _por_rm(resultado)
    assert "Sin comunicación" in f["RM6"]["Alertas"]
    assert "Sin datos DDP" in f["RM3"]["Alertas"]
    assert resultado["no_evaluadas"] == [{"RM": "RM9", "Motivo": "RM sin datos en consulta_valores"}]
    assert resultado["resumen"][0]["gradualidad"] == 100


def test_rec_sin_notificar_usa_fecha_corte():
    corte = date(2025, 1, 10)
    assert gp.plazo_reclamo("55", date(1, 1, 1), 7, corte) == corte
    assert gp.plazo_reclamo("0", date(2024, 1, 1), 7, corte) is None
    assert gp.plazo_reclamo("55", None, 7, corte) is None


def test_reglas_sueltas():
    assert gp.gradualidad_355(None, None, None, None) == (0, "No regulariza")
    assert gp.gradualidad_355(date(2024, 1, 1), None, None, None)[0] == 100
    assert gp.gradualidad_355(date(2025, 1, 1), date(2024, 1, 1), date(2024, 2, 1), date(2024, 6, 1))[0] == 0
    ok, motivos = gp.cumple_rs007("030301", 10, None, "0621")
    assert not ok and "Sin UIT del año anterior" in motivos
    assert gp.cumple_rs007("030301", 999999, 100, "0621")[1] == ["Ingreso mayor a 150 UIT"]
    assert gp.gradualidad_007("030301", 200, 100, 300, "0621", date(2024, 3, 1), date(2024, 1, 1),
                              date(2024, 2, 1), None) == (0, "Regulariza fuera del plazo de gradualidad")
    assert gp.redondear(2.5) == 3


def test_comunicaciones_ccuu_y_sigad():
    filas = gp.preparar_consulta_valores(gp.leer_plano(plano([
        cv(A, "R1", 202403, "010101", 10), cv(B, "R2", 202403, "053100", 10)]), gp.COLS["consulta_valores"]))
    gp.completar_formulario(filas)
    assert [f["form"] for f in filas] == ["0621", "0601"]
    ccuu = pd.DataFrame({"RUC del contribuyente": [A], "Periodo tributario": ["202403"],
                         "Tributo asociado": ["010101"], "Nro. de Comunicación": ["CU1"],
                         "Fecha de emisión de la Comunicación": ["01/07/2024"],
                         "Fecha de notificación de la Comunicación": ["05/07/2024"]})
    assert gp.aplicar_ccuu(filas, ccuu) == 1
    assert filas[0]["fec_not_comu"] == date(2024, 7, 5)
    assert filas[0]["fin_plazo_subsana"] == date(2024, 7, 10)
    sigad = pd.DataFrame({"RUC": [B], "periodo": ["202403"], "codtri": ["053100"], "comunicacion": ["SG1"],
                          "form": ["0601"], "fec_emi": ["01/07/2024"], "fec_not": ["02/07/2024"],
                          "fec_ini_plazo": ["03/07/2024"], "fec_fin_plazo": ["05/07/2024"]})
    assert gp.aplicar_sigad(filas, sigad) == 1
    assert filas[1]["num_comunicacion"] == "SG1"
    with pytest.raises(gp.ErrorGradualidad):
        gp.aplicar_ccuu(filas, pd.DataFrame({"x": [1]}))
    with pytest.raises(gp.ErrorGradualidad):
        gp.aplicar_sigad(filas, pd.DataFrame({"x": [1]}))


def test_querys():
    sql = gp.query_consulta_valores(pd.DataFrame({"RM": ["RM1", "RM1", "O'X"]}))
    assert "'RM1',\n'O''X'" in sql and "{VALOR}" not in sql
    filas = gp.leer_plano(PLANOS["consulta_valores.txt"], gp.COLS["consulta_valores"])
    contenido, info = gp.querys_por_ruc(filas)
    assert info == {"rucs": 3, "periodo_min": 202403, "periodo_max": 202406, "periodo_min_ingresos": 202301}
    with zipfile.ZipFile(io.BytesIO(contenido)) as zf:
        assert len(zf.namelist()) == 8
        for n in zf.namelist():
            q = zf.read(n).decode()
            assert "{RUCS}" not in q and "{PERMIN}" not in q and A in q
        assert "202301" in zf.read("q_cas621_rs_078_2021_ingresos.sql").decode()
    with pytest.raises(gp.ErrorGradualidad):
        gp.querys_por_ruc([])


def test_errores_de_entrada():
    with pytest.raises(gp.ErrorGradualidad):
        gp.evaluar(CHASKI, {})
    with pytest.raises(gp.ErrorGradualidad):
        gp.leer_chaski(_excel(pd.DataFrame({"X": [1]})))
    with pytest.raises(gp.ErrorGradualidad):
        gp.leer_chaski(_excel(pd.DataFrame({"RM": [""]})))
    assert gp.clasificar_plano("otro.txt") is None
    assert gp.parse_fecha("xx") is None


def _excel(df):
    buf = io.BytesIO()
    df.to_excel(buf, index=False)
    return buf.getvalue()


def test_excel(resultado):
    wb = openpyxl.load_workbook(io.BytesIO(gp.generar_excel(resultado)))
    assert wb.sheetnames == ["Evaluacion", "Resumen", "No evaluadas"]
    assert wb["Evaluacion"].max_row == 7


# ---------------------------------------------------------------- endpoints

def test_pagina(client):
    assert client.get("/gradualidad/").status_code == 200


def test_api_query_valores(client):
    r = client.post("/gradualidad/api/query-valores", files={"chaski": ("chaski.xlsx", _chaski_bytes())})
    assert r.status_code == 200 and r.headers["x-total-rm"] == "7"
    r = client.post("/gradualidad/api/query-valores", files={"chaski": ("c.xlsx", b"no es excel")})
    assert r.status_code == 400


def test_api_querys(client):
    r = client.post("/gradualidad/api/querys",
                    files={"consulta_valores": ("consulta_valores.txt", PLANOS["consulta_valores.txt"])})
    assert r.status_code == 200 and r.headers["x-rucs"] == "3"
    r = client.post("/gradualidad/api/querys", files={"consulta_valores": ("c.txt", b"cab\n")})
    assert r.status_code == 400


def test_api_evaluar(client):
    files = [("chaski", ("chaski.xlsx", _chaski_bytes()))] + [("planos", (n, c)) for n, c in PLANOS.items()]
    files.append(("planos", ("otro.txt", b"x")))
    r = client.post("/gradualidad/api/evaluar", files=files,
                    data={"fecha_corte": "2024-12-31", "feriados_extra": "02/01/2024"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["total"] == 6 and j["ignorados"] == ["otro.txt"] and j["faltan_opcionales"] == ["cpe"]
    assert base64.b64decode(j["excel"])[:2] == b"PK"
    r = client.post("/gradualidad/api/evaluar", files=files, data={"feriados_extra": "malo"})
    assert r.status_code == 400
    r = client.post("/gradualidad/api/evaluar", files=files, data={"fecha_corte": "malo"})
    assert r.status_code == 400
    r = client.post("/gradualidad/api/evaluar", files=[files[0], files[1]])
    assert r.status_code == 400 and "Faltan planos" in r.json()["detail"]
