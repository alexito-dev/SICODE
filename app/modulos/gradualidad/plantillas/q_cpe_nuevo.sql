/*Query que muestra los comprobantes de pago electrónicos emitidos en un periodo determinado */
/* Servidor: infp01s3 , online : CPE(online) , BD CPE(cpe) */
select c.num_ruc, "NOMBRE" as ddp_nombre, c.cod_cpe, c.num_serie_cpe, c.num_cpe,c.cod_tipo_cpe,date(c.fec_emision) as fec_emision,mto_importe_total 
from t4241cabcpe c 

where 
c.cod_cpe in(  '01','03' ) /* 01 Factura, 03 Boleta */
and c.ind_estado ='0' /* activo */
and c.ind_rechazo ='0'
and  YEAR (c.fec_emision) * 100 + MONTH (c.fec_emision) BETWEEN {PERMIN} and {PERMAX}

and c.num_ruc in (
{RUCS}
)

union

select c.num_ruc, "NOMBRE" as ddp_nombre, c.cod_cpe, c.num_serie_cpe, c.num_desde, '' as cod_tipo_cpe,date(c.fec_emision) as fec_emision,  mto_importe_total 
 
 from t4704detresbol c

where year(c.fec_emision)*100 +   month(c.fec_emision)  BETWEEN {PERMIN} and {PERMAX}
 and c.ind_estado = "0"
 and c.num_ruc in (
{RUCS}
) 
