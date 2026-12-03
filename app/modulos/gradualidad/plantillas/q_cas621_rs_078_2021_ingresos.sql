/* query que descarga las casillas para verificar si tuvo o no ingresos o perdidas y renta del form 621 */
select c.t03lltt_ruc as ruc,  DDP_NOMBRE,  t03rectifica  , c.t03formulario as formulario, c.t03periodo as periodo, c.t03norden as num_orden, 

trim(c.t03f_presenta || " " || trim(m.t04i_valor))   as fecha_de_pres,
case when trim(d.t04i_valor) is null then '0' else trim(d.t04i_valor) end as CAS_100,
case when trim(e.t04i_valor) is null then '0' else trim(e.t04i_valor) end as CAS_105 ,
case when trim(f.t04i_valor) is null then '0' else trim(f.t04i_valor) end as CAS_112,
case when trim(g.t04i_valor) is null then '0' else trim(g.t04i_valor) end as CAS_127 ,
case when trim(h.t04i_valor) is null then '0' else trim(h.t04i_valor) end as CAS_160,
case when trim(i.t04i_valor) is null then '0' else trim(i.t04i_valor) end as CAS_102 ,
case when trim(j.t04i_valor) is null then '0' else trim(j.t04i_valor) end as CAS_126,
case when trim(k.t04i_valor) is null then '0' else trim(k.t04i_valor) end as CAS_162,
case when trim(l.t04i_valor) is null then '0' else trim(l.t04i_valor) end as CAS_301


from ddp a, t03djcab c, outer t04djdet d , outer t04djdet e ,
outer t04djdet f , outer t04djdet g , outer t04djdet h , outer t04djdet i ,outer t04djdet j , outer t04djdet k ,
outer t04djdet l , outer t04djdet m
where a.ddp_numruc = c.t03lltt_ruc
and c.t03norden = d.t04norden
and c.t03norden = e.t04norden
and c.t03norden = f.t04norden
and c.t03norden = g.t04norden
and c.t03norden = h.t04norden
and c.t03norden = i.t04norden
and c.t03norden = j.t04norden
and c.t03norden = k.t04norden
and c.t03norden = l.t04norden
and c.t03norden = m.t04norden

and c.t03nabono = d.t04nabono
and c.t03nabono = e.t04nabono
and c.t03nabono = f.t04nabono
and c.t03nabono = g.t04nabono
and c.t03nabono = h.t04nabono
and c.t03nabono = i.t04nabono
and c.t03nabono = j.t04nabono
and c.t03nabono = k.t04nabono
and c.t03nabono = l.t04nabono
and c.t03nabono = m.t04nabono

and c.t03formulario = d.t04formulario
and c.t03formulario = e.t04formulario
and c.t03formulario = f.t04formulario
and c.t03formulario = g.t04formulario
and c.t03formulario = h.t04formulario
and c.t03formulario = i.t04formulario
and c.t03formulario = j.t04formulario
and c.t03formulario = k.t04formulario
and c.t03formulario = l.t04formulario
and c.t03formulario = m.t04formulario

and d.t04casilla in ('100')
and e.t04casilla in ('105')
and f.t04casilla in ('112')
and g.t04casilla in ('127')
and h.t04casilla in ('160')
and i.t04casilla in ('102')
and j.t04casilla in ('126')
and k.t04casilla in ('162')
and l.t04casilla in ('301')
and m.t04casilla in ('058')

and c.t03formulario in ('0621') 
and  cast(c.t03periodo as int) between  {PERMIN} and {PERMAX}
and c.t03lltt_ruc in (
{RUCS}
)
