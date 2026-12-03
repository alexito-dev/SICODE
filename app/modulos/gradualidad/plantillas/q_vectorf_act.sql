/* Query que muestra el vector fiscal actual */
select  v.vfp_numruc as ruc,v.vfp_codtri as codtri,v.vfp_fecvig as fecdesde,date(today) as fechasta,
case 
when vfp_esta_e ='0' then trim('EXONERADO')
when vfp_esta_e ='1' then trim('AFECTO')
else vfp_esta_e end as estado,
vfp_exodes as fec_exo_desde,
vfp_exohas as fec_exo_hasta,
today as fechaact

from vfp v

where v.vfp_numruc in 
(
{RUCS}
)
