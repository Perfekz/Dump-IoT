from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import RLock
from uuid import UUID, uuid4

from app.schemas.classification import (
    AcceptanceDecision,
    ClassificationInferenceResponse,
    ClassificationMetadata,
    VisionPrediction,
)
from app.schemas.pending_classification import MaterialName


PENDING_REVIEW_TTL = timedelta(minutes=10)
MAX_PENDING_OBJECTS = 10


class PendingSessionBusyError(ValueError):
    pass


class PendingQueueFullError(ValueError):
    pass


class PendingObjectNotFoundError(LookupError):
    pass


class PendingObjectForbiddenError(PermissionError):
    pass


class PendingReviewConflictError(ValueError):
    pass


@dataclass
class PendingClassification:
    pending_id: UUID
    machine_session_id: UUID
    user_id: int | None
    anonymous_session_id: int | None
    metadata: ClassificationMetadata
    image_bytes: bytes
    image_media_type: str
    prediction: VisionPrediction
    original_decision: AcceptanceDecision
    created_at: datetime
    expires_at: datetime
    status: str = "PENDING"
    material_confirmado: MaterialName | None = None
    decision_efectiva: AcceptanceDecision | None = None
    machine_result: ClassificationInferenceResponse | None = None
    request_sha256: str = ""


class PendingClassificationStore:
    def __init__(self) -> None:
        self._items: dict[UUID, PendingClassification] = {}
        self._lock = RLock()

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def purge_expired(self, now: datetime | None = None) -> None:
        current_time = now or datetime.now(timezone.utc)
        with self._lock:
            expired = [
                pending_id
                for pending_id, item in self._items.items()
                if item.expires_at <= current_time
            ]
            for pending_id in expired:
                del self._items[pending_id]

    def find_by_event(
        self,
        *,
        event_id: UUID,
        machine_session_id: UUID,
        user_id: int | None,
        anonymous_session_id: int | None = None,
        request_sha256: str,
    ) -> PendingClassification | None:
        with self._lock:
            self._purge_expired_locked(datetime.now(timezone.utc))
            for item in self._items.values():
                if item.metadata.event_id != event_id:
                    continue
                if (
                    item.machine_session_id != machine_session_id
                    or item.user_id != user_id
                    or item.anonymous_session_id != anonymous_session_id
                    or item.request_sha256 != request_sha256
                ):
                    raise PendingReviewConflictError(
                        "El event_id ya está pendiente con otros datos o sesión."
                    )
                return item
        return None

    def create(
        self,
        *,
        machine_session_id: UUID,
        user_id: int | None,
        anonymous_session_id: int | None = None,
        metadata: ClassificationMetadata,
        image_bytes: bytes,
        image_media_type: str,
        prediction: VisionPrediction,
        original_decision: AcceptanceDecision,
        request_sha256: str,
        now: datetime | None = None,
    ) -> tuple[PendingClassification, bool]:
        if (user_id is None) == (anonymous_session_id is None):
            raise ValueError("La revisión debe pertenecer a un usuario o sesión anónima.")
        current_time = now or datetime.now(timezone.utc)
        with self._lock:
            self._purge_expired_locked(current_time)
            for item in self._items.values():
                if item.metadata.event_id == metadata.event_id:
                    if (
                        item.request_sha256 != request_sha256
                        or item.machine_session_id != machine_session_id
                        or item.user_id != user_id
                        or item.anonymous_session_id != anonymous_session_id
                    ):
                        raise PendingReviewConflictError(
                            "El event_id ya está pendiente con otros datos o sesión."
                        )
                    return item, False
                if (
                    item.machine_session_id == machine_session_id
                    and item.status in {"PENDING", "PROCESSING"}
                ):
                    raise PendingSessionBusyError(
                        "Ya hay un objeto pendiente de revisión en esta sesión."
                    )

            active_count = sum(
                item.status in {"PENDING", "PROCESSING"}
                for item in self._items.values()
            )
            if active_count >= MAX_PENDING_OBJECTS:
                raise PendingQueueFullError(
                    "La cola temporal de revisión está llena."
                )

            item = PendingClassification(
                pending_id=uuid4(),
                machine_session_id=machine_session_id,
                user_id=user_id,
                anonymous_session_id=anonymous_session_id,
                metadata=metadata,
                image_bytes=image_bytes,
                image_media_type=image_media_type,
                prediction=prediction,
                original_decision=original_decision,
                created_at=current_time,
                expires_at=current_time + PENDING_REVIEW_TTL,
                request_sha256=request_sha256,
            )
            self._items[item.pending_id] = item
            return item, True

    def get_for_user(
        self,
        *,
        user_id: int,
        machine_session_id: UUID,
    ) -> PendingClassification | None:
        with self._lock:
            self._purge_expired_locked(datetime.now(timezone.utc))
            matching = [
                item
                for item in self._items.values()
                if item.user_id == user_id
                and item.anonymous_session_id is None
                and item.machine_session_id == machine_session_id
            ]
            return max(matching, key=lambda item: item.created_at, default=None)

    def get_for_anonymous_session(
        self,
        *,
        anonymous_session_id: int,
        machine_session_id: UUID,
    ) -> PendingClassification | None:
        with self._lock:
            self._purge_expired_locked(datetime.now(timezone.utc))
            matching = [
                item
                for item in self._items.values()
                if item.anonymous_session_id == anonymous_session_id
                and item.machine_session_id == machine_session_id
            ]
            return max(matching, key=lambda item: item.created_at, default=None)

    def get_image(
        self,
        *,
        pending_id: UUID,
        user_id: int | None = None,
        anonymous_session_id: int | None = None,
        machine_session_id: UUID,
    ) -> PendingClassification:
        with self._lock:
            self._purge_expired_locked(datetime.now(timezone.utc))
            item = self._items.get(pending_id)
            if item is None:
                raise PendingObjectNotFoundError("El objeto pendiente expiró o no existe.")
            if (
                item.user_id != user_id
                or item.anonymous_session_id != anonymous_session_id
                or item.machine_session_id != machine_session_id
            ):
                raise PendingObjectForbiddenError(
                    "El objeto no pertenece a tu sesión de máquina."
                )
            if item.status != "PENDING" or not item.image_bytes:
                raise PendingObjectNotFoundError(
                    "La imagen ya no está disponible para revisión."
                )
            return item

    def claim_review(
        self,
        *,
        pending_id: UUID,
        user_id: int | None = None,
        anonymous_session_id: int | None = None,
        machine_session_id: UUID,
        material: MaterialName,
    ) -> tuple[PendingClassification, bool]:
        with self._lock:
            self._purge_expired_locked(datetime.now(timezone.utc))
            item = self._items.get(pending_id)
            if item is None:
                raise PendingObjectNotFoundError("El objeto pendiente expiró o no existe.")
            if (
                item.user_id != user_id
                or item.anonymous_session_id != anonymous_session_id
                or item.machine_session_id != machine_session_id
            ):
                raise PendingObjectForbiddenError(
                    "El objeto no pertenece a tu sesión de máquina."
                )
            if item.status == "COMPLETED":
                if item.material_confirmado != material:
                    raise PendingReviewConflictError(
                        "Este objeto ya fue confirmado con otra categoría."
                    )
                return item, False
            if item.status == "PROCESSING":
                raise PendingReviewConflictError(
                    "La confirmación de este objeto ya está en proceso."
                )
            item.status = "PROCESSING"
            item.material_confirmado = material
            return item, True

    def complete_review(
        self,
        item: PendingClassification,
        *,
        decision: AcceptanceDecision,
        machine_result: ClassificationInferenceResponse,
    ) -> None:
        with self._lock:
            item.decision_efectiva = decision
            item.machine_result = machine_result
            item.image_bytes = b""
            item.status = "COMPLETED"

    def reset_review(self, item: PendingClassification) -> None:
        with self._lock:
            if item.status == "PROCESSING":
                item.status = "PENDING"
                item.material_confirmado = None

    def get_for_machine(
        self,
        *,
        pending_id: UUID,
        machine_id: str,
    ) -> PendingClassification:
        with self._lock:
            self._purge_expired_locked(datetime.now(timezone.utc))
            item = self._items.get(pending_id)
            if item is None:
                raise PendingObjectNotFoundError("El resultado expiró o no existe.")
            if item.metadata.machine_id != machine_id:
                raise PendingObjectForbiddenError(
                    "El objeto no corresponde a esta máquina."
                )
            return item

    def _purge_expired_locked(self, now: datetime) -> None:
        expired = [
            pending_id
            for pending_id, item in self._items.items()
            if item.expires_at <= now
        ]
        for pending_id in expired:
            del self._items[pending_id]


pending_classification_store = PendingClassificationStore()
