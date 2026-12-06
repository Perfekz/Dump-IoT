import hashlib
import secrets

from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from app.models.sesion_anonima import SesionAnonima


def create_anonymous_session(db: Session) -> tuple[SesionAnonima, str]:
    access_token = secrets.token_urlsafe(32)
    session = SesionAnonima(
        access_token_hash=hashlib.sha256(access_token.encode("utf-8")).hexdigest()
    )
    db.add(session)
    try:
        db.commit()
        db.refresh(session)
        return session, access_token
    except SQLAlchemyError:
        db.rollback()
        raise
