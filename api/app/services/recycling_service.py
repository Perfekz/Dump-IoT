from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.categoria_material import CategoriaMaterial
from app.models.detalle_transaccion import DetalleTransaccion
from app.models.historial_reciclaje import HistorialReciclaje
from app.models.sesion_anonima import SesionAnonima
from app.models.usuario import Usuario


class RecyclingValidationError(ValueError):
    pass


def weight_is_allowed(category: CategoriaMaterial, weight: Decimal | None) -> bool:
    if weight is None:
        return False
    if category.peso_minimo is not None and weight < category.peso_minimo:
        return False
    if category.peso_maximo is not None and weight > category.peso_maximo:
        return False
    return True


def create_recycling_transaction(
    db: Session,
    *,
    id_usuario: int | None,
    id_sesion_anonima: int | None,
    detalles: list[dict[str, object]],
) -> HistorialReciclaje:
    try:
        if (id_usuario is None) == (id_sesion_anonima is None):
            raise RecyclingValidationError(
                "La transacción debe tener un usuario o una sesión anónima, pero no ambos."
            )

        usuario = db.get(Usuario, id_usuario) if id_usuario is not None else None
        if id_usuario is not None and usuario is None:
            raise RecyclingValidationError("El usuario no existe.")
        if id_sesion_anonima is not None and db.get(SesionAnonima, id_sesion_anonima) is None:
            raise RecyclingValidationError("La sesión anónima no existe.")

        transaction = HistorialReciclaje(
            id_usuario=id_usuario,
            id_sesion_anonima=id_sesion_anonima,
            puntos_totales=0,
        )
        db.add(transaction)

        points_total = 0
        for detail in detalles:
            category_id = int(detail["id_categoria"])
            quantity = int(detail["cantidad_categoria"])
            weight = detail["peso_promedio_categoria"]
            if not isinstance(weight, Decimal) and weight is not None:
                raise RecyclingValidationError("El peso promedio no es válido.")

            category = db.get(CategoriaMaterial, category_id)
            if category is None:
                raise RecyclingValidationError("La categoría no existe.")
            if not weight_is_allowed(category, weight):
                raise RecyclingValidationError(
                    f"El peso no está dentro del rango permitido para "
                    f"{category.nombre_categoria}."
                )

            generated_points = category.puntos_otorgados * quantity
            points_total += generated_points
            db.add(
                DetalleTransaccion(
                    transaccion=transaction,
                    id_categoria=category.id_categoria,
                    cantidad_categoria=quantity,
                    peso_promedio_categoria=weight,
                    puntos_generados=generated_points,
                )
            )

        transaction.puntos_totales = points_total
        if id_usuario is not None:
            db.execute(
                update(Usuario)
                .where(Usuario.id_usuario == id_usuario)
                .values(puntos_acumulados=Usuario.puntos_acumulados + points_total)
            )
        db.commit()
        db.refresh(transaction)
        return transaction
    except RecyclingValidationError:
        db.rollback()
        raise
    except SQLAlchemyError:
        db.rollback()
        raise


def list_session_history(db: Session, id_sesion_anonima: int) -> list[HistorialReciclaje]:
    if db.get(SesionAnonima, id_sesion_anonima) is None:
        return []
    return list(
        db.scalars(
            select(HistorialReciclaje)
            .where(HistorialReciclaje.id_sesion_anonima == id_sesion_anonima)
            .order_by(HistorialReciclaje.fecha_transaccion.desc())
        )
    )
