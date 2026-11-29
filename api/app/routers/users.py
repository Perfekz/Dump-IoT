from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_admin
from app.models.usuario import Usuario
from app.schemas.user import UserProfileUpdate, UserResponse


router = APIRouter(tags=["usuarios"])


@router.get("/users/me", response_model=UserResponse, summary="Consultar mi perfil")
def get_my_profile(user: Usuario = Depends(get_current_user)) -> Usuario:
    return user


@router.patch("/users/me", response_model=UserResponse, summary="Editar mi perfil")
def update_my_profile(
    payload: UserProfileUpdate,
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Usuario:
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "EMPTY_UPDATE", "message": "Indica al menos un campo para actualizar."},
        )
    if "nombre" in changes and changes["nombre"] is not None:
        user.nombre = changes["nombre"].strip()
    if "correo" in changes and changes["correo"] is not None:
        user.correo = str(changes["correo"]).lower()

    try:
        db.commit()
        db.refresh(user)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "EMAIL_ALREADY_REGISTERED", "message": "El correo ya está registrado."},
        ) from exc
    return user


@router.get("/admin/users", response_model=list[UserResponse], summary="Listar usuarios")
def list_users(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _: Usuario = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[Usuario]:
    return list(
        db.scalars(
            select(Usuario)
            .order_by(Usuario.id_usuario)
            .limit(limit)
            .offset(offset)
        )
    )


@router.get(
    "/admin/users/{user_id}",
    response_model=UserResponse,
    summary="Consultar un usuario",
)
def get_user(
    user_id: int,
    _: Usuario = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Usuario:
    user = db.get(Usuario, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "USER_NOT_FOUND", "message": "El usuario no existe."},
        )
    return user
