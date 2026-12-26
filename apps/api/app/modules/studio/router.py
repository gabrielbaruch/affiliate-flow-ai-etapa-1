import uuid

from fastapi import APIRouter, Depends, Response, status

from app.core.errors import NotFoundError, ProviderError
from app.modules.auth.dependencies import CurrentAdmin, DbSession, require_admin
from app.modules.studio import service
from app.modules.studio.schemas import StudioAnalysis, StudioCreate, StudioCreated, VoiceStatus
from app.modules.video.router import video_detail
from app.modules.video.schemas import VideoDetail
from app.modules.voice.base import VoiceError
from app.modules.voice.registry import provider_of

router = APIRouter(tags=["studio"], dependencies=[Depends(require_admin)])
SAMPLE = (
    "Oi! Esta é a voz do seu vídeo. O preço informado é de R$ 129,90."
    " Confira todos os detalhes no link."
)


@router.get("/products/{product_id}/studio", response_model=StudioAnalysis)
def analyze(product_id: uuid.UUID, db: DbSession):
    return service.analyze(db, product_id)


@router.post("/studio/videos", response_model=StudioCreated, status_code=status.HTTP_201_CREATED)
def create(payload: StudioCreate, db: DbSession, admin: CurrentAdmin):
    videos, seconds = service.create(db, admin, payload)
    return {"videos": videos, "seconds": seconds}


@router.post(
    "/videos/{video_id}/versions", response_model=VideoDetail, status_code=status.HTTP_201_CREATED
)
def add_version(video_id: uuid.UUID, db: DbSession, admin: CurrentAdmin):
    return video_detail(db, service.add_version(db, admin, video_id))


@router.get("/voices", response_model=VoiceStatus)
def list_voices():
    return service.voice_status()


@router.get("/voices/{voice}/sample")
def voice_sample(voice: str) -> Response:
    """Uma frase fixa, para escolher a voz de ouvido."""
    provider = provider_of(voice)
    if provider is None:
        raise NotFoundError("Voz não encontrada.")
    try:
        speech = provider.speak(SAMPLE, voice, 105)
    except VoiceError as exc:
        raise ProviderError(str(exc)) from exc
    return Response(speech.audio, media_type="audio/wav")
