from __future__ import annotations

import asyncio
import shutil
import tempfile
import time
import wave
from datetime import timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.auth import AuthPrincipal, get_current_principal
from app.db.database import get_db
from app.db.models import VoiceUsageEvent, utcnow
from app.providers.base import ProviderError
from app.providers.speech import (GroqSpeechToTextProvider, MacOSSayTTSProvider,
                                  MockSpeechToTextProvider, build_tts_provider)
from app.services.permissions import has_permission

router = APIRouter(prefix="/api/v1/voice", tags=["voice"])
_stt_lock = asyncio.Lock()
_PROVIDER_MESSAGES = {
    "provider_rate_limit": "Groq ses kotasına ulaşıldı. Biraz bekleyip tekrar deneyin.",
    "local_quota_exhausted": "Yerel ses kullanımı sınırına ulaşıldı.",
    "request_timeout": "Ses yazıya çevrilirken zaman aşımı oluştu.",
    "provider_authentication": "Groq ses hizmeti kimlik doğrulamasını tamamlayamadı.",
    "provider_unavailable": "Groq ses hizmeti şu anda kullanılamıyor.",
    "malformed_response": "Ses hizmeti geçersiz yanıt verdi.",
    "empty_response": "Ses içinde çözümlenebilir Türkçe konuşma bulunamadı.",
}


class SynthesizeInput(BaseModel):
    text: str = Field(min_length=1, max_length=10_000)


def _provider(settings: Settings):
    if settings.voice_stt_provider == "mock":
        return MockSpeechToTextProvider()
    return GroqSpeechToTextProvider(settings)


def _permission(db: Session, principal: AuthPrincipal, key: str) -> None:
    if not has_permission(db, principal.user, key):
        raise HTTPException(status_code=403, detail="Ses özelliğini kullanma yetkiniz yok.")


def _check_quota(db: Session, settings: Settings, duration: int, now) -> str | None:
    recent_minute = db.scalar(select(func.count()).select_from(VoiceUsageEvent).where(
        VoiceUsageEvent.provider == settings.voice_stt_provider,
        VoiceUsageEvent.created_at >= now - timedelta(minutes=1))) or 0
    recent_day = db.scalar(select(func.count()).select_from(VoiceUsageEvent).where(
        VoiceUsageEvent.provider == settings.voice_stt_provider,
        VoiceUsageEvent.created_at >= now - timedelta(days=1))) or 0
    hour_audio = db.scalar(select(func.sum(VoiceUsageEvent.audio_seconds)).where(
        VoiceUsageEvent.provider == settings.voice_stt_provider,
        VoiceUsageEvent.created_at >= now - timedelta(hours=1))) or 0
    day_audio = db.scalar(select(func.sum(VoiceUsageEvent.audio_seconds)).where(
        VoiceUsageEvent.provider == settings.voice_stt_provider,
        VoiceUsageEvent.created_at >= now - timedelta(days=1))) or 0
    if recent_minute >= settings.voice_stt_rpm_limit or recent_day >= settings.voice_stt_rpd_limit:
        return "İstek kotası doldu."
    if hour_audio + duration > settings.voice_stt_audio_seconds_hour_limit:
        return "Saatlik ses süresi kotası doldu."
    if day_audio + duration > settings.voice_stt_audio_seconds_day_limit:
        return "Günlük ses süresi kotası doldu."
    return None


@router.post("/transcribe")
async def transcribe(file: UploadFile = File(...),
                     principal: AuthPrincipal = Depends(get_current_principal),
                     db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> dict:
    _permission(db, principal, "voice.transcribe")
    if Path(file.filename or "").suffix.lower() != ".wav" or file.content_type not in {
        "audio/wav", "audio/x-wav", "audio/wave", "application/octet-stream"}:
        raise HTTPException(status_code=415, detail="Şimdilik yalnızca PCM WAV ses dosyası destekleniyor.")
    temp_path = None
    size = 0
    started = time.monotonic()
    try:
        with tempfile.NamedTemporaryFile(prefix="infinity-stt-", suffix=".wav", delete=False) as temp:
            temp_path = Path(temp.name)
            while chunk := await file.read(64 * 1024):
                size += len(chunk)
                if size > settings.voice_max_upload_bytes:
                    raise HTTPException(status_code=413, detail="Ses dosyası izin verilen boyuttan büyük.")
                temp.write(chunk)
        if size < 44:
            raise HTTPException(status_code=422, detail="WAV dosyası boş veya eksik.")
        try:
            with wave.open(str(temp_path), "rb") as audio:
                if audio.getcomptype() != "NONE" or audio.getnchannels() not in (1, 2):
                    raise HTTPException(status_code=415, detail="PCM mono/stereo WAV biçimi destekleniyor.")
                duration = max(1, (audio.getnframes() + audio.getframerate() - 1) // audio.getframerate())
        except (wave.Error, EOFError, ZeroDivisionError) as exc:
            raise HTTPException(status_code=422, detail="Ses dosyası geçerli PCM WAV değil.") from exc
        if duration > settings.voice_max_audio_seconds:
            raise HTTPException(status_code=413, detail=f"Ses kaydı en fazla {settings.voice_max_audio_seconds} saniye olabilir.")
        provider = _provider(settings)
        async with _stt_lock:
            now = utcnow()
            quota_error = _check_quota(db, settings, duration, now)
            if quota_error:
                db.add(VoiceUsageEvent(organization_id=principal.user.organization_id,
                    user_id=principal.user.id, provider=settings.voice_stt_provider,
                    model=settings.groq_stt_model, status="rejected", category="local_quota_exhausted",
                    audio_seconds=duration, file_bytes=size, created_at=now))
                db.commit()
                raise HTTPException(status_code=429, detail=quota_error)
            usage = VoiceUsageEvent(organization_id=principal.user.organization_id,
                user_id=principal.user.id, provider=provider.name, model=provider.model,
                status="running", audio_seconds=duration, file_bytes=size, created_at=now)
            db.add(usage); db.commit(); db.refresh(usage)
            try:
                transcript = await provider.transcribe(temp_path, "recording.wav")
                usage.status = "succeeded"
                usage.duration_ms = int((time.monotonic() - started) * 1000)
                db.commit()
                return {"text": transcript, "language": "tr", "provider": provider.name,
                    "model": provider.model, "audio_seconds": duration,
                    "integration_mode": "REAL" if provider.name == "groq" else "LOCAL MOCK"}
            except ProviderError as exc:
                usage.status = "failed"; usage.category = exc.category
                usage.duration_ms = int((time.monotonic() - started) * 1000)
                db.commit()
                raise HTTPException(status_code=503,
                    detail=_PROVIDER_MESSAGES.get(exc.category, "Ses yazıya çevrilemedi.")) from exc
    finally:
        if temp_path:
            temp_path.unlink(missing_ok=True)
        await file.close()


@router.post("/synthesize")
async def synthesize(body: SynthesizeInput,
                     principal: AuthPrincipal = Depends(get_current_principal),
                     db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> FileResponse:
    _permission(db, principal, "voice.synthesize")
    if not settings.voice_tts_enabled:
        raise HTTPException(status_code=503, detail="Türkçe seslendirme devre dışı.")
    text = body.text.strip()
    if len(text) > settings.voice_tts_max_chars:
        raise HTTPException(status_code=413, detail=f"Seslendirilecek metin en fazla {settings.voice_tts_max_chars} karakter olabilir.")
    try:
        tts = build_tts_provider(settings)
        path = await tts.synthesize(text)
    except ProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return FileResponse(path, media_type="audio/wav", filename="infinity-ai-yanit.wav",
                        background=BackgroundTask(shutil.rmtree, path.parent, ignore_errors=True))
