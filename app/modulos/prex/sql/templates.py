"""Consultas SQL del modelo de prescripción.

Marcadores que se reemplazan con datos de la Ficha del Valor:

    {ruc}         -> RUC del contribuyente                         (antes: '+RUC+')
    {tributo}     -> código de tributo del valor, p. ej. 064101    (antes: '+Tributo+')
    {periodo}     -> periodo del valor en formato AAAAMM           (antes: '+Periodo+')
    {cgb_rec}     -> N° de REC, ya entre comillas                  (antes: '+cgb_rec+')
    {cgb_valores} -> N° de valores, ya entre comillas              (antes: '+cgbb+')

`scope` indica cuántas veces se genera la consulta:
    "valor" -> una por cada valor de la ficha (usa tributo y periodo del valor)
    "ficha" -> una sola vez para todo el PDF (usa los REC)

`import_columns` es el orden de columnas del SELECT; sirve para leer el resultado que se importa
cuando el archivo no trae encabezados. `required` son las columnas que el análisis necesita.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class SqlQueryTemplate:
    id: str
    code: str
    title: str
    description: str
    sql_template: str
    scope: str  # "valor" | "ficha"
    import_columns: tuple[str, ...]
    required: tuple[str, ...]


SQL_TEMPLATES: tuple[SqlQueryTemplate, ...] = (
    SqlQueryTemplate(
        id="fraccionamiento",
        code="Consulta 01",
        title="prescrip_fraccionamiento",
        description="Solicitudes de fraccionamiento / aplazamiento del valor (interrumpen y pueden suspender la prescripción).",
        scope="valor",
        import_columns=(
            "num_exp_fra", "fecsoli", "fechari", "num_doc", "cod_tri",
            "num_doc_rin", "ctd_cuotas", "num_ruc_ori", "monto", "cod_tip_doc",
        ),
        required=("num_exp_fra", "fecsoli"),
        sql_template="""\
SELECT	sol.num_exp_fra,
	DATE(sol.fec_solfra) fecsoli,
	DATE(ri_.fec_rin) fechari,
	deu.num_doc,
	deu.cod_tri,
	ri_.num_doc_rin,
	ri_.ctd_cuotas,
	sol.num_ruc_ori,
	deu.mto_aco_ri AS monto,
	ri_.cod_tip_doc
FROM	sol_fra sol,
	deu_aco deu,
	OUTER ri_fra ri_
WHERE	sol.num_exp_fra=ri_.num_exp_fra
AND	sol.num_exp_fra=deu.num_exp_fra
AND	ri_.cod_tip_doc NOT IN ('017002','017502','017004','017504')
AND	sol.num_ruc='{ruc}'
AND	deu.cod_tri='{tributo}'
AND	deu.per_doc='{periodo}'""",
    ),
    SqlQueryTemplate(
        id="coactiva",
        code="Consulta 02",
        title="prescrip_coactiva",
        description="Resoluciones coactivas del REC (requerimientos de pago, embargos) con su fecha de notificación.",
        scope="ficha",
        import_columns=(
            "num_rc", "fecha", "notifica", "ind_eta_rc", "ind_est_rc", "estado", "num_ruc", "num_exp",
            "num_exp_ori", "mto_emb", "numletra", "def_doc", "cod_tip_doc", "auxiliar", "ejecutor",
        ),
        required=("num_rc", "fecha"),
        sql_template="""\
SELECT	a.num_rc,
	DATE(fec_emi) AS fecha,
	''||nts01_SQL_Fec_Not(a.num_rc, a.num_ruc) notifica,
	a.ind_eta_rc,
	a.ind_est_rc,
	""||sgs32_extrae_glosa('ind_est_rc', a.ind_est_rc) AS Estado,
	a.num_ruc,
	a.num_exp,
	a.num_exp_ori,
	e.mto_emb,
	""||sgs32_Num_to_Letra(mto_emb) AS numletra,
	''||sgs32_Extrae_Def('def_documento',a.cod_tip_doc,'1') def_doc,
	a.cod_tip_doc,
	""||dcs01_nombre_funci('01',cod_aux) AS Auxiliar,
	""||dcs01_nombre_funci('01',cod_eje) AS Ejecutor
FROM	res_coa a LEFT OUTER JOIN embargos e
ON	a.num_rc=e.num_rc
AND	a.num_ruc=e.num_ruc
WHERE	a.num_exp_ori IN (SELECT j.num_acu FROM exp_coa j WHERE j.num_exp_coa IN ({cgb_rec}))
OR	a.num_exp IN (SELECT g.num_exp_coa FROM exp_coa g WHERE g.num_exp_coa IN ({cgb_rec}))
AND	a.cod_tip_doc NOT IN ('007310','007710')
ORDER BY a.num_rc""",
    ),
    SqlQueryTemplate(
        id="pagos",
        code="Consulta 03",
        title="pag_tri (pagos)",
        description="Pagos imputados a los valores de la ficha.",
        scope="ficha",
        import_columns=(
            "num_ruc_imp", "boleta", "num_doc_imp", "per_doc", "cod_tri_imp", "cod_tri_aso", "fec_doc", "pagado",
        ),
        required=("num_doc_imp", "fec_doc"),
        sql_template="""\
SELECT\tnum_ruc_imp,
\tcod_for||'-'||num_doc AS boleta,
\tnum_doc_imp,
\tper_doc,
\tcod_tri_imp,
\tcod_tri_aso,
\tfec_doc,
\tmto_tri+mto_cap+mto_int AS pagado
FROM\tpag_tri
WHERE\tnum_doc_imp IN ({cgb_valores})""",
    ),
    SqlQueryTemplate(
        id="no_habido",
        code="Consulta 04",
        title="t1283nohab (no habido)",
        description="Historial de condición de No Habido del contribuyente por RUC.",
        scope="ficha",
        import_columns=(
            "num_ruc", "fec_nohab", "fec_nohab_2", "tipo", "num_documento", "cod_tiporetorno", "cnt_nohallado",
        ),
        required=("num_ruc", "fec_nohab"),
        sql_template="""\
SELECT\tnum_ruc,
\tfec_nohab,
\tfec_nohab,
\t'NO HABIDO' AS TIPO,
\t'' AS num_documento,
\t'' AS cod_tiporetorno,
\t0 AS cnt_Nohallado
FROM\tt1283nohab
WHERE\tnum_ruc='{ruc}'""",
    ),
)

TEMPLATES_BY_ID = {t.id: t for t in SQL_TEMPLATES}
