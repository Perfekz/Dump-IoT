from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AnonymousSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id_sesion_anonima: int
    fecha_inicio: datetime
    access_token: str
