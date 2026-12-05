"""seed standard material categories with initial point values

Revision ID: 20261204_0007
Revises: 20261204_0006
Create Date: 2026-12-04

"""
import unicodedata
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261204_0007"
down_revision: Union[str, Sequence[str], None] = "20261204_0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


DEFAULT_CATEGORIES = (
    ("BOTELLA_PLASTICA", 10),
    ("CARTON", 0),
    ("LATA", 15),
    ("VIDRIO", 0),
)


def _category_key(name: str) -> str:
    normalized = unicodedata.normalize("NFKD", name).casefold()
    return "".join(character for character in normalized if character.isalnum())


def upgrade() -> None:
    categories = sa.table(
        "categorias_material",
        sa.column("nombre_categoria", sa.String(length=50)),
        sa.column("peso_minimo", sa.Numeric(10, 3)),
        sa.column("peso_maximo", sa.Numeric(10, 3)),
        sa.column("puntos_otorgados", sa.Integer()),
    )
    connection = op.get_bind()
    existing_names = connection.execute(
        sa.select(categories.c.nombre_categoria)
    ).scalars().all()

    for name, points in DEFAULT_CATEGORIES:
        matching = [
            existing_name
            for existing_name in existing_names
            if _category_key(existing_name) == _category_key(name)
        ]
        if len(matching) > 1:
            raise RuntimeError(
                f"Hay varias categorías equivalentes a {name}; "
                "resuelve los duplicados antes de migrar."
            )
        if matching:
            continue
        connection.execute(
            categories.insert().values(
                nombre_categoria=name,
                peso_minimo=None,
                peso_maximo=None,
                puntos_otorgados=points,
            )
        )
        existing_names.append(name)


def downgrade() -> None:
    # Preserve categories that administrators may have edited or used in history.
    pass
