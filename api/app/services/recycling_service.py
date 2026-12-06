import unicodedata
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.categoria_material import CategoriaMaterial
from app.models.detalle_transaccion import DetalleTransaccion
from app.models.evento_clasificacion import EventoClasificacion
from app.models.historial_reciclaje import HistorialReciclaje
from app.models.sesion_anonima import SesionAnonima
from app.models.sesion_maquina import SesionMaquina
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
        transaction = _stage_recycling_transaction(
            db,
            id_usuario=id_usuario,
            id_sesion_anonima=id_sesion_anonima,
            detalles=detalles,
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


def award_accepted_session_items(
    db: Session,
    *,
    session: SesionMaquina,
) -> tuple[int, bool]:
    events = list(
        db.scalars(
            select(EventoClasificacion)
            .where(
                EventoClasificacion.id_sesion_maquina == session.id_sesion_maquina,
                EventoClasificacion.id_transaccion.is_(None),
            )
            .with_for_update()
        )
    )
    accepted_events = [
        event
        for event in events
        if isinstance(event.decision_efectiva, dict)
        and event.decision_efectiva.get("status") == "ACCEPTED"
    ]
    if not accepted_events:
        return 0, False

    categories_by_name: dict[str, list[CategoriaMaterial]] = {}
    for category in db.scalars(select(CategoriaMaterial)):
        category_key = _category_key(category.nombre_categoria)
        categories_by_name.setdefault(category_key, []).append(category)

    grouped_details: dict[int, tuple[int, Decimal]] = {}
    for event in accepted_events:
        if not event.material_confirmado:
            raise RecyclingValidationError(
                "La clasificación aceptada no tiene un material confirmado."
            )
        matching_categories = categories_by_name.get(
            _category_key(event.material_confirmado),
            [],
        )
        if len(matching_categories) != 1:
            raise RecyclingValidationError(
                "Debe existir exactamente una categoría configurada para "
                f"{event.material_confirmado}."
            )
        category = matching_categories[0]
        weight_kg = event.weight_g / Decimal("1000")
        if not weight_is_allowed(category, weight_kg):
            raise RecyclingValidationError(
                f"El peso no está dentro del rango permitido para "
                f"{category.nombre_categoria}."
            )
        quantity, weight_total = grouped_details.get(
            category.id_categoria,
            (0, Decimal("0")),
        )
        grouped_details[category.id_categoria] = (quantity + 1, weight_total + weight_kg)

    details = []
    for category_id, (quantity, weight_total) in grouped_details.items():
        details.append(
            {
                "id_categoria": category_id,
                "cantidad_categoria": quantity,
                "peso_promedio_categoria": (weight_total / quantity).quantize(
                    Decimal("0.001")
                ),
            }
        )

    transaction = _stage_recycling_transaction(
        db,
        id_usuario=session.id_usuario,
        id_sesion_anonima=None,
        detalles=details,
    )
    for event in accepted_events:
        event.id_transaccion = transaction.id_transaccion
    return transaction.puntos_totales, True


def summarize_anonymous_machine_session(
    db: Session,
    *,
    machine_session_id,
) -> dict[str, int]:
    events = list(
        db.scalars(
            select(EventoClasificacion).where(
                EventoClasificacion.id_sesion_maquina == machine_session_id
            )
        )
    )
    categories_by_name: dict[str, list[CategoriaMaterial]] = {}
    for category in db.scalars(select(CategoriaMaterial)):
        categories_by_name.setdefault(
            _category_key(category.nombre_categoria),
            [],
        ).append(category)

    summary = {
        "botellas_plasticas": 0,
        "latas": 0,
        "objetos_invalidos": 0,
        "puntos_obtenidos": 0,
    }
    for event in events:
        decision = event.decision_efectiva
        if not isinstance(decision, dict):
            continue
        if decision.get("status") != "ACCEPTED":
            summary["objetos_invalidos"] += 1
            continue
        if not event.material_confirmado:
            raise RecyclingValidationError(
                "La clasificación aceptada no tiene un material confirmado."
            )

        category_key = _category_key(event.material_confirmado)
        matching_categories = categories_by_name.get(category_key, [])
        if len(matching_categories) != 1:
            raise RecyclingValidationError(
                "Debe existir exactamente una categoría configurada para "
                f"{event.material_confirmado}."
            )
        category = matching_categories[0]
        weight_kg = event.weight_g / Decimal("1000")
        if not weight_is_allowed(category, weight_kg):
            raise RecyclingValidationError(
                f"El peso no está dentro del rango permitido para "
                f"{category.nombre_categoria}."
            )
        summary["puntos_obtenidos"] += category.puntos_otorgados
        if category_key == _category_key("BOTELLA_PLASTICA"):
            summary["botellas_plasticas"] += 1
        elif category_key == _category_key("LATA"):
            summary["latas"] += 1

    return summary


def _stage_recycling_transaction(
    db: Session,
    *,
    id_usuario: int | None,
    id_sesion_anonima: int | None,
    detalles: list[dict[str, object]],
) -> HistorialReciclaje:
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
    db.flush()
    return transaction


def _category_key(name: str) -> str:
    normalized = unicodedata.normalize("NFKD", name).casefold()
    return "".join(character for character in normalized if character.isalnum())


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
