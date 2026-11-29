from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.usuario import Usuario
from app.schemas.auth import PasswordChangeRequest, RegisterRequest, TokenResponse
from app.schemas.user import UserResponse
from app.dependencies.auth import get_current_user
from app.security import (
    JWTConfigurationError,
    create_access_token,
    get_jwt_secret,
    hash_password,
    verify_password,
)


router = APIRouter(prefix="/auth", tags=["autenticación"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar una cuenta de cliente",
)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> Usuario:
    user = Usuario(
        nombre=payload.nombre.strip(),
        correo=str(payload.correo).lower(),
        contrasena_hash=hash_password(payload.contrasena),
        rol="registrado",
        puntos_acumulados=0,
        puntos_canjeados=0,
    )
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
        return user
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "EMAIL_ALREADY_REGISTERED", "message": "El correo ya está registrado."},
        ) from exc


@router.post("/token", response_model=TokenResponse, summary="Iniciar sesión")
def login(
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> TokenResponse:
    try:
        get_jwt_secret()
    except JWTConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "AUTH_NOT_CONFIGURED", "message": str(exc)},
        ) from exc

    user = db.scalar(
        select(Usuario).where(Usuario.correo == form.username.strip().lower())
    )
    if user is None or not verify_password(form.password, user.contrasena_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "message": "Correo o contraseña incorrectos."},
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        token = create_access_token(user.id_usuario)
    except JWTConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "AUTH_NOT_CONFIGURED", "message": str(exc)},
        ) from exc
    return TokenResponse(access_token=token)


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT, summary="Cambiar contraseña")
def change_password(
    payload: PasswordChangeRequest,
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    if not verify_password(payload.contrasena_actual, user.contrasena_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_CURRENT_PASSWORD", "message": "La contraseña actual no coincide."},
        )

    user.contrasena_hash = hash_password(payload.contrasena_nueva)
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise
