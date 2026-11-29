from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.auth import require_admin
from app.models.usuario import Usuario
from app.schemas.category import CategoryCreate, CategoryResponse, CategoryUpdate
from app.services.category_service import create_category, list_categories, update_category


router = APIRouter(prefix="/categories", tags=["categorías"])


@router.get(
    "",
    response_model=list[CategoryResponse],
    summary="Consultar categorías de materiales",
)
def get_categories(db: Session = Depends(get_db)) -> list[CategoryResponse]:
    return [CategoryResponse.model_validate(category) for category in list_categories(db)]


@router.post(
    "",
    response_model=CategoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Crear una categoría",
)
def post_category(
    payload: CategoryCreate,
    _: Usuario = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CategoryResponse:
    try:
        category = create_category(db, payload)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_CATEGORY", "message": str(exc)},
        ) from exc
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "CATEGORY_ALREADY_EXISTS", "message": "El nombre ya está en uso."},
        ) from exc
    return CategoryResponse.model_validate(category)


@router.patch(
    "/{category_id}",
    response_model=CategoryResponse,
    summary="Editar una categoría",
)
def patch_category(
    category_id: int,
    payload: CategoryUpdate,
    _: Usuario = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CategoryResponse:
    try:
        category = update_category(db, category_id, payload)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_CATEGORY", "message": str(exc)},
        ) from exc
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "CATEGORY_ALREADY_EXISTS", "message": "El nombre ya está en uso."},
        ) from exc
    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "CATEGORY_NOT_FOUND", "message": "La categoría no existe."},
        )
    return CategoryResponse.model_validate(category)
