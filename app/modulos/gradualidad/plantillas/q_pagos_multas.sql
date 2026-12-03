
select 
crt_numruc as ruc, crt_formul as form, crt_ndocpa as doc_pago,  
crt_fecpag as fec_pago, crt_perpag as periodo, crt_codtri as cod_tributo,

case
when t.tri_inf = '' or t.tri_inf is null then 

case

when crt_formul = '1663' then 
 (select  "0" || substr(trim(a.doc_valdec),1,3) || "0" || substr (trim(a.doc_valdec),4,1) as codigo_asociado
from doc p
join doc c
    on c.doc_formul = p.doc_formul
    and c.doc_numdoc = p.doc_numdoc
    and c.doc_codcas = p.doc_codcas + 2
join doc a
    on a.doc_formul = p.doc_formul
    and a.doc_numdoc = p.doc_numdoc
   and a.doc_codcas = 661 + ((p.doc_codcas - 401 ) / 5)
where MOD(p.doc_codcas - 401 , 5) = 0
and p.doc_valdec = crt_perpag
/*and c.doc_valdec = '6091'*/
 and "0" || substr(trim(c.doc_valdec),1,3) || "0" || substr (trim(c.doc_valdec),4,1) = crt_codtri
and p.doc_formul = crt_formul
and p.doc_numdoc = crt_ndocpa
)

when  crt_formul = '1662' then
( select "0" || substr(trim(x.doc_valdec),1,3) || "0" || substr (trim(x.doc_valdec),4,1) as codigo_asociado 
from doc x
where x.doc_formul = crt_formul
and x.doc_numdoc = crt_ndocpa
and x.doc_codcas = '608'  
) 
else "No encuentro" end 

else t.tri_inf  end as tri_Asociado,

crt_imptri+crt_impint as mto_pago

from crt, ddp, outer t870rei_det t
where ddp_numruc = crt_numruc

and crt_docori  = t.num_doc_rei
and crt_perpag = t.per_doc
and crt_codtri = t.cod_tri
and t.ind_accion = '2'


and crt_indpag in ("1","5")
and crt_indaju = '0'
and crt_estado = '00'
and crt_codtri in (
'060401',
'064401'
)

and crt_perpag*1 BETWEEN {PERMIN} and {PERMAX}

and crt_numruc in  (
{RUCS}
)
order by 1,5,6,3 asc
