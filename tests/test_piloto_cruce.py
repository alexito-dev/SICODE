"""Cruce de deuda acogida contra pagos (módulo piloto)."""
import pandas as pd
import pytest

from app.modulos.piloto import logic

COLS = ["num_doc_rin", "num_ruc", "cod_tri", "per_doc", "num_doc", "tipo"] + [f"x{i}" for i in range(15)]
COLS += ["fec_ap", "mto_aco_sol"]


@pytest.fixture()
def archivos(tmp_path):
    filas = [
        ["R1", "20100000001", "010101", "202301", "D1", "FRACC 36"] + [""] * 15 + ["15/02/2023", 1000],
        ["R1", "20100000001", "080201", "202302", "D2", "FRACC 36"] + [""] * 15 + ["15/02/2023", 500],
        ["R2", "20100000002", "080300", "202303", "D3", "RRAF"] + [""] * 15 + ["01/03/2023", 700],
    ]
    pagos = pd.DataFrame(
        {
            "ruc": ["20100000001", "20100000001", "20100000001", "20100000002", "20100000009"],
            "doc_pago": ["P1", "P2", "P3", "P4", "P5"],
            "doc_que_paga": ["R1", "R1", "X", "R2", "P5"],
            "fec_pago": ["16/02/2023", "20/03/2023", "01/01/2020", "02/03/2023", "03/03/2023"],
            "periodo": ["202301", "202302", "202305", "202303", "202301"],
            "cod_tributo": ["10101", "80201", "80300", "80300", "80300"],
            "mto_pago": [10, 20, 30, 40, 50],
        }
    )
    d, p = tmp_path / "deuda.xlsx", tmp_path / "pagos.xlsx"
    pd.DataFrame(filas, columns=COLS).to_excel(d, index=False)
    pagos.to_excel(p, index=False)
    return str(d), str(p)


def test_cruce_sin_ria(archivos):
    df, monto = logic.ejecutar_cruce(*archivos)
    assert len(df) == 4
    assert list(df.columns)[:2] == ["TipoCruce", "ruc"]
    assert monto == pytest.approx(0.0)


def test_cruce_con_ria_y_monto(archivos):
    df, monto = logic.ejecutar_cruce(*archivos, ria_num="R1")
    assert len(df) == 2
    assert monto == pytest.approx(1500)
    assert set(df["TipoCruce"]) <= {"PAGO FRACCIONAMIENTO", "PAGO DEUDA ACOGIDA (RIA)"}


def test_cruce_ria_inexistente(archivos):
    with pytest.raises(ValueError, match="No se encontraron pagos"):
        logic.ejecutar_cruce(*archivos, ria_num="ZZ")


def test_validacion_de_tipo(archivos):
    with pytest.raises(ValueError, match="REFINANCIAMIENTO"):
        logic.ejecutar_cruce(*archivos, validar_tipo="FRACC")
    df, _ = logic.ejecutar_cruce(*archivos, validar_tipo="RRAF")
    assert len(df) == 4


def test_variantes_fracc_y_rraf(archivos):
    df, _ = logic.ejecutar_cruce_rraf(*archivos)
    assert set(df["TipoCruce"]) <= {"PAGO RRAF", "PAGO DEUDA ACOGIDA (RRAF)", "PAGO SUELTO"}


def test_resumen():
    df = pd.DataFrame(
        {
            "TipoCruce": ["PAGO RRAF", "PAGO SUELTO", "PAGO FRACCIONAMIENTO", "PAGO DEUDA ACOGIDA (RIA)"],
            "mto_pago": [1, 2, 3, "x"],
        }
    )
    r = logic.result_summary(df, 99)
    assert r["total"] == 4 and r["pagos_rraf"] == 1 and r["pagos_sueltos"] == 1
    assert r["monto_total"] == pytest.approx(6.0) and r["monto_acogido"] == pytest.approx(99.0)


def test_fecha_y_carga(tmp_path):
    assert logic.fmt_fecha("5/3/2024") == "05/03/2024"
    assert logic.fmt_fecha(None) == ""
    f = tmp_path / "a.xlsx"
    pd.DataFrame({" Col A ": [1]}).to_excel(f, index=False)
    assert list(logic.cargar_excel(str(f)).columns) == ["col a"]
    with pytest.raises(ValueError):
        logic.cargar_excel(str(tmp_path / "no.xlsx"))
