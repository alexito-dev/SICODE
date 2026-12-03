/* EJECUTAR EN EL SERVIDOR LOCAL PRICO Y MEPECO */
select distinct

d.ddp_numreg  as directorio,

d.ddp_numruc as ruc,

case
when d.ddp_flag22='00' then trim('HABIDO')
when d.ddp_flag22='01' then trim('NO HALLADO SE MUDO DE DOMICILIO')
when d.ddp_flag22='02' then trim('NO HALLADO FALLECIO')
when d.ddp_flag22='03' then trim('NO HALLADO NO EXISTE DOMICILIO')
when d.ddp_flag22='04' then trim('NO HALLADO CERRADO')
when d.ddp_flag22='05' then trim('NO HALLADO NRO.PUERTA NO EXISTE')
when d.ddp_flag22='06' then trim('NO HALLADO DESTINATARIO DESCONOCIDO')
when d.ddp_flag22='07' then trim('NO HALLADO RECHAZADO')
when d.ddp_flag22='08' then trim('NO HALLADO OTROS MOTIVOS')
when d.ddp_flag22='09' then trim('PENDIENTE')
when d.ddp_flag22='10' then trim('NO APLICABLE')
when d.ddp_flag22='11' then trim('POR VERIFICAR')
when d.ddp_flag22='12' then trim('NO HABIDO')
when d.ddp_flag22='20' then trim('NO HALLADO')
when d.ddp_flag22='21' then trim('NO EXISTE LA DIRECCION DECLARADA')
when d.ddp_flag22='22' then trim('DOMICILIO CERRADO')
when d.ddp_flag22='23' then trim('NEGATIVA RECEPCION X PERSONA CAPAZ')
when d.ddp_flag22='24' then trim('AUSENCIA DE PERSONA CAPAZ')
when d.ddp_flag22='40' then trim('DEVUELTO')
else trim(d.ddp_flag22) end as condicion, 

case 
when d.ddp_estado='00' then trim('ACTIVO')
when d.ddp_estado='01' then trim('BAJA PROVISIONAL')
when d.ddp_estado='02' then trim('BAJA PROV. POR OFICIO')
when d.ddp_estado='03' then trim('SUSPENSION TEMPORAL')
when d.ddp_estado='04' then trim('ANUL.PROVI.-ACTO ILICITO')
when d.ddp_estado='10' then trim('BAJA DEFINITIVA')
when d.ddp_estado='11' then trim('BAJA DE OFICIO')
when d.ddp_estado='12' then trim('BAJA MULT.INSCR. Y OTROS')
when d.ddp_estado='20' then trim('NUM. INTERNO IDENTIF.')
when d.ddp_estado='21' then trim('OTROS OBLIGADOS')
when d.ddp_estado='22' then trim('INSCRITO EN NOTARIA-RRPP')
when d.ddp_estado='30' then trim('ANULACION - ERROR SUNAT')
when d.ddp_estado='31' then trim('ANULACION - ACTO ILICITO')
else trim(d.ddp_estado) end as estado,
d.ddp_tpoemp as tipo,
c.cve_period as Periodo,

c.cve_fecven as Venc_normal,

z.ves_fecvto as Venc_especial,

case 
when z.ves_fecvto is null then c.cve_fecven
when date(z.ves_fecvto) < date(c.cve_fecven) then c.cve_fecven
else z.ves_fecvto end  as Venc_Final


from ddp d, cve c, outer ves z

where d.ddp_numruc = z.ves_numruc

and c.cve_terruc = substr(d.ddp_numruc,11,1)
/*no cambiar*/
and c.cve_codtri in ( '010101', '030301')

and z.ves_perpag = c.cve_period 

and cast(c.cve_period as int)  BETWEEN {PERMIN} and {PERMAX}

and d.ddp_numruc in (
{RUCS}
)
