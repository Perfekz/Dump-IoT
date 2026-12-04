from app.models import (
    Base,
    CategoriaMaterial,
    DetalleTransaccion,
    HistorialReciclaje,
    CorreccionClasificacion,
    SesionAnonima,
    SesionMaquina,
    Usuario,
)


def test_initial_er_metadata_contains_proposed_tables() -> None:
    table_names = set(Base.metadata.tables)

    assert table_names == {
        "usuarios",
        "sesiones_anonimas",
        "categorias_material",
        "historial_reciclaje",
        "detalle_transaccion",
        "premios",
        "historial_recompensas",
        "eventos_clasificacion",
        "sesiones_maquina",
        "correcciones_clasificacion",
    }

    assert SesionMaquina.__tablename__ == "sesiones_maquina"
    assert CorreccionClasificacion.__tablename__ == "correcciones_clasificacion"


def test_transaction_requires_one_owner_type() -> None:
    constraints = {
        constraint.name
        for constraint in HistorialReciclaje.__table__.constraints
    }

    assert "ck_historial_una_sola_sesion" in constraints


def test_foreign_keys_match_er_relations() -> None:
    user_fk = next(iter(HistorialReciclaje.__table__.c.id_usuario.foreign_keys))
    anonymous_fk = next(
        iter(HistorialReciclaje.__table__.c.id_sesion_anonima.foreign_keys)
    )
    transaction_fk = next(
        iter(DetalleTransaccion.__table__.c.id_transaccion.foreign_keys)
    )
    category_fk = next(
        iter(DetalleTransaccion.__table__.c.id_categoria.foreign_keys)
    )

    assert user_fk.target_fullname == "usuarios.id_usuario"
    assert anonymous_fk.target_fullname == "sesiones_anonimas.id_sesion_anonima"
    assert transaction_fk.target_fullname == "historial_reciclaje.id_transaccion"
    assert category_fk.target_fullname == "categorias_material.id_categoria"
