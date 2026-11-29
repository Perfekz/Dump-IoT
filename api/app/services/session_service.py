from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from app.models.sesion_anonima import SesionAnonima


def create_anonymous_session(db: Session) -> SesionAnonima:
    session = SesionAnonima()
    db.add(session)
    try:
        db.commit()
        db.refresh(session)
        return session
    except SQLAlchemyError:
        db.rollback()
        raise
