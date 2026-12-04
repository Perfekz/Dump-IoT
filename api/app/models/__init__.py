from app.db.base import Base
from app.models.usuario import Usuario
from app.models.sesion_anonima import SesionAnonima
from app.models.categoria_material import CategoriaMaterial
from app.models.historial_reciclaje import HistorialReciclaje
from app.models.detalle_transaccion import DetalleTransaccion
from app.models.premio import Premio
from app.models.historial_recompensa import HistorialRecompensa
from app.models.evento_clasificacion import EventoClasificacion
from app.models.sesion_maquina import SesionMaquina
from app.models.correccion_clasificacion import CorreccionClasificacion

__all__ = [
    "Base",
    "Usuario",
    "SesionAnonima",
    "CategoriaMaterial",
    "HistorialReciclaje",
    "DetalleTransaccion",
    "Premio",
    "HistorialRecompensa",
    "EventoClasificacion",
    "SesionMaquina",
    "CorreccionClasificacion",
]
