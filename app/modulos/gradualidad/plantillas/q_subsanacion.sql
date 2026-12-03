/* Query que muestra si subsanaron la presentacion de la DDJJ */
/* infp10s1, bancos, recauda */
select c.t03lltt_ruc as ruc,  c.t03periodo as periodo, t03rectifica as rectificatoria , c.t03formulario as formulario,  
c.t03norden as num_orden, trim(c.t03f_presenta || " " ||  NVL(trim(a1.t04i_valor), '00:00:00'))   as fecha_de_presenta


from ddp a, t03djcab c,  outer t04djdet a1 
where a.ddp_numruc = c.t03lltt_ruc
and c.t03norden = a1.t04norden


and c.t03nabono = a1.t04nabono


and c.t03formulario = a1.t04formulario
and a1.t04casilla in ('058')


and t03formulario in ('0621','0601','0118','0119','1611','0114','0648','0617','0626','0615',
'0695','0697','0693','0708','0710','0706','0704','0702','0709') 

and cast (t03periodo as int) BETWEEN {PERMIN} and {PERMAX}
and c.t03lltt_ruc in (
{RUCS}
)
