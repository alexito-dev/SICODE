/* servidor infp05s2, Online: PRICO-MEPECO, BD: RSIRAT */
SELECT
	d.ddp_numruc as ruc,	d.ddp_nombre as nombre,	
    v.num_val,
    substr((nts01_sql_fec_not(v.num_val , v.num_ruc)),1,32) as fec_not_val,
    v.per_doc,	v.cod_tri, 	date(v.fec_emi) AS fec_emi,	v.cod_tri_aso,
	substr( vas05_etapa_alt (v.num_val),1,100	) etp_alter,
	v.mto_tri,
	(
		CASE
		WHEN v.cod_eta = '01' THEN
			'Emitido'
		WHEN v.cod_eta = '02' THEN
			'Notificado'
		WHEN v.cod_eta = '03' THEN
			'EnCobranza'
		END
	) AS Etapa,
	(
		CASE
		WHEN v.ind_sal = '0' THEN
			'Extinguido'
		WHEN v.ind_sal = '1' THEN
			'Pendiente'
		END
	) AS Saldo_valor,
	v.num_exp_coa,
	substr((nts01_sql_fec_not (v.num_exp_coa, v.num_ruc)),1,32) AS fec_not_rec, 
	
 
   ( select a.t544numdoc 
 from t544eopgen a left join t567detcom b on a.t544indice = b.t567indice 
 where   a.t544numruc  = v.num_ruc
and b.t567codtri = v.cod_tri_aso 
and b.t567period = v.per_doc
and a.t544tipo = '2' ) as    num_comunicacion,

(select case when b.t567formul in ('0114','0118','0119') then '0621'
       when b.t567formul in ('0600') then '0601'
       else  b.t567formul
  end  
  from t544eopgen a left join t567detcom b on a.t544indice = b.t567indice 
 where   a.t544numruc  = v.num_ruc
and b.t567codtri = v.cod_tri_aso 
and b.t567period = v.per_doc 
and a.t544tipo = '2') as form,

(select a.t544fecemi
from t544eopgen a left join t567detcom b on a.t544indice = b.t567indice 
where   a.t544numruc  = v.num_ruc
and b.t567codtri = v.cod_tri_aso 
and b.t567period = v.per_doc 
and a.t544tipo = '2') as fec_comu,

   
  
  (select a.t544fecnot
  from t544eopgen a left join t567detcom b on a.t544indice = b.t567indice 
where   a.t544numruc  = v.num_ruc
and b.t567codtri = v.cod_tri_aso 
and b.t567period = v.per_doc
and a.t544tipo = '2' ) as fec_not_comu,
  
  
   (select date(substr(sgs33_suma_dias_ha (date(a.t544fecnot), 1, 0),	1,10))
   from t544eopgen a left join t567detcom b on a.t544indice = b.t567indice 
where   a.t544numruc  = v.num_ruc
and b.t567codtri = v.cod_tri_aso 
and b.t567period = v.per_doc
and a.t544tipo = '2' ) AS inicio_plazo_subsana,
  
  (select date(substr(sgs33_suma_dias_ha (date(a.t544fecnot), 3, 0),	1,10))
  from t544eopgen a left join t567detcom b on a.t544indice = b.t567indice 
where   a.t544numruc  = v.num_ruc
and b.t567codtri = v.cod_tri_aso 
and b.t567period = v.per_doc 
and a.t544tipo = '2') AS fin_plazo_subsana


 
FROM
	ddp d
left JOIN valores v ON d.ddp_numruc = v.num_ruc
WHERE	v.num_val in ( 
{VALOR}
 )
