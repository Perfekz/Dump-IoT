from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.session import AnonymousSessionResponse
from app.services.session_service import create_anonymous_session


router = APIRouter(prefix="/anonymous-sessions", tags=["sesiones"])


@router.post(
    "",
    response_model=AnonymousSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Crear una sesión anónima",
)
def create_session(db: Session = Depends(get_db)) -> AnonymousSessionResponse:
    session, access_token = create_anonymous_session(db)
    return AnonymousSessionResponse(
        id_sesion_anonima=session.id_sesion_anonima,
        fecha_inicio=session.fecha_inicio,
        access_token=access_token,
    )
