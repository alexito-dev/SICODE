/* Query que muestra el vector fiscal HISTORICO */
select hv.hvp_numruc as ruc,hv.hvp_codtri as codtri,
case
/*when hv.hvp_fecvig = '01/01/0001' then hv.hvp_fecbaj*/
 when hv.hvp_fecvig = '01/01/0001' then  d.dds_inicio
else hv.hvp_fecvig
end as fecdesde,
hv.hvp_fecbaj as fechasta,

case 
when hv.hvp_esta_e ='0' then trim('EXONERADO')
when hv.hvp_esta_e ='1' then trim('AFECTO')
else hv.hvp_esta_e end as estado,
hv.hvp_exodes as fec_exo_desde,
hv.hvp_exohas as fec_exo_hasta,
today as fechaact


from hvp hv
left join dds  d  on d.dds_numruc = hv.hvp_numruc

where hv.hvp_numruc in
(
{RUCS}
)
