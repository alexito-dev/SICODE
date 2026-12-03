select ddp_numruc as ruc, trim(replace(ddp_nombre,chr(09), '')) as ddp_nombre, 

	trim(
		sgs49_Busca_Direcc (ddp_numruc)
	) AS direcc, 
    ddp_numreg
from ddp
where ddp_numruc in (
{RUCS}
)
