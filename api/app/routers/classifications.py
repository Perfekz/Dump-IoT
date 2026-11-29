import hmac
import os
from json import JSONDecodeError

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError

from app.schemas.classification import (
    ClassificationInferenceResponse,
    ClassificationMetadata,
)
from app.services.classification_input import (
    MAX_IMAGE_BYTES,
    InvalidImageError,
    validate_image,
)
from app.vision.contracts import VisionProvider
from app.vision.provider import UnavailableVisionProvider, VisionUnavailableError
from app.validation_errors import translate_validation_errors


router = APIRouter(prefix="/classifications", tags=["clasificaciones"])


def get_vision_provider() -> VisionProvider:
    return UnavailableVisionProvider()


def verify_machine_access(
    x_machine_key: str | None = Header(default=None),
) -> None:
    expected_key = os.getenv("MACHINE_API_KEY")
    if expected_key:
        if x_machine_key is None or not hmac.compare_digest(x_machine_key, expected_key):
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "INVALID_MACHINE_KEY",
                    "message": "La clave de máquina falta o no es válida.",
                },
            )
        return

    allow_unauthenticated = (
        os.getenv("ALLOW_UNAUTHENTICATED_MACHINES", "false").lower() == "true"
    )
    if not allow_unauthenticated:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "MACHINE_AUTH_NOT_CONFIGURED",
                "message": "No se configuró la autenticación para las máquinas.",
            },
        )


@router.post(
    "",
    response_model=ClassificationInferenceResponse,
    summary="Clasificar una imagen enviada por una máquina",
    description=(
        "Valida los metadatos y la imagen, y devuelve únicamente la inferencia "
        "visual. No determina aceptación ni asigna puntos."
    ),
    responses={
        401: {"description": "La clave de máquina falta o no es válida."},
        413: {
            "description": "La imagen supera el tamaño o las dimensiones máximas permitidas."
        },
        415: {
            "description": "La imagen no es válida o su formato no está admitido."
        },
        422: {
            "description": "La solicitud o sus metadatos no cumplen el formato requerido."
        },
        502: {
            "description": "El proveedor de visión devolvió dimensiones distintas a las de la imagen."
        },
        503: {
            "description": "La autenticación de máquinas o el proveedor de visión no están disponibles."
        },
    },
)
async def classify_image(
    metadata: str = Form(..., description="Metadatos de clasificación codificados como JSON."),
    image: UploadFile = File(
        ...,
        description="Imagen JPEG o PNG enviada por la máquina.",
    ),
    _: None = Depends(verify_machine_access),
    vision_provider: VisionProvider = Depends(get_vision_provider),
) -> ClassificationInferenceResponse:
    try:
        parsed_metadata = ClassificationMetadata.model_validate_json(metadata)
    except JSONDecodeError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "INVALID_METADATA",
                "message": "El campo metadata debe contener JSON válido.",
            },
        ) from exc
    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "INVALID_METADATA",
                "message": "Los metadatos enviados no son válidos.",
                "errors": translate_validation_errors(exc.errors()),
            },
        ) from exc

    image_content = await image.read(MAX_IMAGE_BYTES + 1)
    try:
        validated_image = validate_image(image_content, image.content_type)
    except InvalidImageError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc

    try:
        prediction = await run_in_threadpool(
            vision_provider.predict,
            validated_image.content,
        )
    except VisionUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "VISION_UNAVAILABLE", "message": str(exc)},
        ) from exc

    if prediction.image_width != validated_image.width or (
        prediction.image_height != validated_image.height
    ):
        raise HTTPException(
            status_code=502,
            detail={
                "code": "VISION_RESULT_IMAGE_MISMATCH",
                "message": (
                    "El proveedor de visión devolvió dimensiones que no coinciden "
                    "con la imagen enviada."
                ),
            },
        )

    return ClassificationInferenceResponse(
        event_id=parsed_metadata.event_id,
        machine_id=parsed_metadata.machine_id,
        prediction=prediction,
    )
