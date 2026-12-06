import hashlib

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.sesion_anonima import SesionAnonima


def get_current_anonymous_session(
    x_anonymous_session_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> SesionAnonima:
    if not x_anonymous_session_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "ANONYMOUS_SESSION_REQUIRED",
                "message": "Inicia una sesión anónima para continuar.",
            },
        )

    token_hash = hashlib.sha256(
        x_anonymous_session_token.encode("utf-8")
    ).hexdigest()
    session = db.scalar(
        select(SesionAnonima).where(SesionAnonima.access_token_hash == token_hash)
    )
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "INVALID_ANONYMOUS_SESSION",
                "message": "La sesión anónima no es válida.",
            },
        )
    return session
