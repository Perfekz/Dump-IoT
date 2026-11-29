from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.categoria_material import CategoriaMaterial
from app.schemas.category import CategoryCreate, CategoryUpdate


def list_categories(db: Session) -> list[CategoriaMaterial]:
    return list(db.scalars(select(CategoriaMaterial).order_by(CategoriaMaterial.id_categoria)))


def create_category(db: Session, payload: CategoryCreate) -> CategoriaMaterial:
    if not payload.nombre_categoria.strip():
        raise ValueError("El nombre de la categoría no puede estar vacío.")
    if (
        payload.peso_minimo is not None
        and payload.peso_maximo is not None
        and payload.peso_minimo > payload.peso_maximo
    ):
        raise ValueError("El peso mínimo no puede superar el peso máximo.")

    category = CategoriaMaterial(
        nombre_categoria=payload.nombre_categoria.strip(),
        peso_minimo=payload.peso_minimo,
        peso_maximo=payload.peso_maximo,
        puntos_otorgados=payload.puntos_otorgados,
    )
    db.add(category)
    try:
        db.commit()
        db.refresh(category)
        return category
    except IntegrityError:
        db.rollback()
        raise


def update_category(
    db: Session,
    category_id: int,
    payload: CategoryUpdate,
) -> CategoriaMaterial | None:
    category = db.get(CategoriaMaterial, category_id)
    if category is None:
        return None

    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise ValueError("Indica al menos un campo para actualizar.")
    for field in ("nombre_categoria", "puntos_otorgados"):
        if field in changes and changes[field] is None:
            raise ValueError(f"{field} no puede ser nulo.")
    if "nombre_categoria" in changes:
        changes["nombre_categoria"] = changes["nombre_categoria"].strip()
        if not changes["nombre_categoria"]:
            raise ValueError("El nombre de la categoría no puede estar vacío.")

    minimum = changes.get("peso_minimo", category.peso_minimo)
    maximum = changes.get("peso_maximo", category.peso_maximo)
    if minimum is not None and maximum is not None and minimum > maximum:
        raise ValueError("El peso mínimo no puede superar el peso máximo.")

    for field, value in changes.items():
        setattr(category, field, value)
    try:
        db.commit()
        db.refresh(category)
        return category
    except IntegrityError:
        db.rollback()
        raise
