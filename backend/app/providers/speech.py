from __future__ import annotations

import asyncio
import base64
import shutil
import subprocess
import sys
import tempfile
import wave
from abc import ABC, abstractmethod
from pathlib import Path

import httpx

from app.config import Settings
from app.providers.base import ProviderError


class SpeechToTextProvider(ABC):
    name: str
    model: str

    @abstractmethod
    async def transcribe(self, path: Path, filename: str) -> str: ...


class GroqSpeechToTextProvider(SpeechToTextProvider):
    name = "groq"

    def __init__(self, settings: Settings):
        self.api_key = settings.groq_api_key
        self.base_url = settings.groq_base_url.rstrip("/")
        self.model = settings.groq_stt_model
        self.timeout = settings.voice_stt_timeout_seconds

    async def transcribe(self, path: Path, filename: str) -> str:
        if not self.api_key:
            raise ProviderError("Speech provider is not configured", provider=self.name,
                model=self.model, category="provider_not_configured", failure_stage="configuration")
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                with path.open("rb") as audio:
                    response = await client.post(f"{self.base_url}/audio/transcriptions",
                        headers={"Authorization": f"Bearer {self.api_key}"},
                        data={"model": self.model, "language": "tr", "response_format": "json"},
                        files={"file": (filename, audio, "audio/wav")})
        except httpx.TimeoutException as exc:
            raise ProviderError("Speech provider timed out", retryable=True, provider=self.name,
                model=self.model, category="request_timeout", failure_stage="speech_upload") from exc
        except httpx.HTTPError as exc:
            raise ProviderError("Speech provider connection failed", retryable=True,
                provider=self.name, model=self.model, category="provider_unavailable",
                failure_stage="speech_upload") from exc
        if response.status_code >= 400:
            if response.status_code in {401, 403}:
                category = "provider_authentication"
            elif response.status_code == 429:
                category = "provider_rate_limit"
            elif response.status_code >= 500:
                category = "provider_unavailable"
            else:
                category = "speech_request_rejected"
            raise ProviderError("Speech provider rejected the request", retryable=False,
                status_code=response.status_code, provider=self.name, model=self.model,
                category=category, failure_stage="speech_response")
        try:
            payload = response.json()
        except ValueError as exc:
            raise ProviderError("Speech provider returned malformed output", provider=self.name,
                model=self.model, category="malformed_response", failure_stage="speech_decode") from exc
        text = payload.get("text") if isinstance(payload, dict) else None
        if not isinstance(text, str) or not text.strip():
            raise ProviderError("Speech provider returned empty text", provider=self.name,
                model=self.model, category="empty_response", failure_stage="speech_decode")
        return text.strip()


class MockSpeechToTextProvider(SpeechToTextProvider):
    name = "mock"
    model = "mock-transcription"

    async def transcribe(self, path: Path, filename: str) -> str:
        return "[MOCK] Kurgusal Türkçe ses girdisi"


class TextToSpeechProvider(ABC):
    name: str
    voice: str

    @abstractmethod
    async def synthesize(self, text: str) -> Path: ...


class MacOSSayTTSProvider(TextToSpeechProvider):
    name = "macos-say"
    voice = "Yelda"

    def __init__(self, settings: Settings):
        self.timeout = settings.voice_tts_command_timeout_seconds

    async def synthesize(self, text: str) -> Path:
        if not shutil.which("say") or not shutil.which("afconvert"):
            raise ProviderError("Yerel Türkçe ses aracı bu işletim sisteminde bulunamadı.",
                category="tts_not_configured", failure_stage="tts_configuration")
        temp_dir = Path(tempfile.mkdtemp(prefix="infinity-tts-"))
        aiff_path = temp_dir / "response.aiff"
        wav_path = temp_dir / "response.wav"
        try:
            await asyncio.wait_for(asyncio.to_thread(subprocess.run,
                ["say", "-v", self.voice, "-r", "175", "-o", str(aiff_path), text],
                check=True, capture_output=True, timeout=self.timeout), timeout=self.timeout + 1)
            await asyncio.wait_for(asyncio.to_thread(subprocess.run,
                ["afconvert", "-f", "WAVE", "-d", "LEI16@22050", str(aiff_path), str(wav_path)],
                check=True, capture_output=True, timeout=self.timeout), timeout=self.timeout + 1)
            if not wav_path.is_file() or wav_path.stat().st_size < 44:
                raise RuntimeError("Audio conversion returned an empty file")
            aiff_path.unlink(missing_ok=True)
            return wav_path
        except (subprocess.SubprocessError, asyncio.TimeoutError, OSError, RuntimeError) as exc:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise ProviderError("Türkçe ses yanıtı üretilemedi.", retryable=False,
                category="tts_generation_failed", failure_stage="tts_generation") from exc


class LinuxEspeakTTSProvider(TextToSpeechProvider):
    """Generate a local PCM WAV with the system eSpeak NG Turkish voice."""
    name = "linux-espeak-ng"

    def __init__(self, settings: Settings):
        self.timeout = settings.voice_tts_command_timeout_seconds
        self.voice = settings.voice_tts_espeak_voice

    async def synthesize(self, text: str) -> Path:
        executable = shutil.which("espeak-ng")
        if not executable:
            raise ProviderError("Linux Türkçe ses aracı bulunamadı; espeak-ng kurulu olmalı.",
                category="tts_not_configured", failure_stage="tts_configuration")
        temp_dir = Path(tempfile.mkdtemp(prefix="infinity-tts-linux-"))
        wav_path = temp_dir / "response.wav"
        try:
            await asyncio.wait_for(asyncio.to_thread(subprocess.run,
                [executable, "-v", self.voice, "-s", "165", "-w", str(wav_path), text],
                check=True, capture_output=True, timeout=self.timeout), timeout=self.timeout + 1)
            if not wav_path.is_file() or wav_path.stat().st_size < 44:
                raise RuntimeError("eSpeak NG returned an empty WAV")
            with wave.open(str(wav_path), "rb") as audio:
                if audio.getcomptype() != "NONE" or audio.getnframes() < 1:
                    raise RuntimeError("eSpeak NG did not return PCM audio")
            return wav_path
        except (subprocess.SubprocessError, asyncio.TimeoutError, OSError, RuntimeError, wave.Error) as exc:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise ProviderError("Linux'ta Türkçe ses yanıtı üretilemedi.", retryable=False,
                category="tts_generation_failed", failure_stage="tts_generation") from exc


class MockTextToSpeechProvider(TextToSpeechProvider):
    name = "mock"
    voice = "mock-silence"

    async def synthesize(self, text: str) -> Path:
        del text
        temp_dir = Path(tempfile.mkdtemp(prefix="infinity-tts-mock-"))
        wav_path = temp_dir / "mock.wav"
        with wave.open(str(wav_path), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(16000)
            audio.writeframes(b"\x00\x00" * 1600)
        return wav_path


class WindowsSapiTTSProvider(TextToSpeechProvider):
    """Use an explicitly installed Windows tr-TR System.Speech voice."""
    name = "windows-sapi"
    voice = "installed tr-TR system voice"

    def __init__(self, settings: Settings):
        self.timeout = settings.voice_tts_command_timeout_seconds

    async def synthesize(self, text: str) -> Path:
        if sys.platform != "win32":
            raise ProviderError("Windows sistem sesi yalnızca Windows'ta kullanılabilir.",
                category="tts_not_configured", failure_stage="tts_configuration")
        powershell = shutil.which("powershell.exe") or shutil.which("pwsh.exe")
        if not powershell:
            raise ProviderError("PowerShell bulunamadı.", category="tts_not_configured",
                failure_stage="tts_configuration")
        temp_dir = Path(tempfile.mkdtemp(prefix="infinity-tts-win-"))
        wav_path = temp_dir / "response.wav"
        # Text is UTF-8/base64 data, not interpolated into the PowerShell source.
        text_b64 = base64.b64encode(text.encode("utf-8")).decode("ascii")
        path_b64 = base64.b64encode(str(wav_path).encode("utf-8")).decode("ascii")
        script = r'''
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$utf8 = [System.Text.Encoding]::UTF8
$text = $utf8.GetString([Convert]::FromBase64String('__TEXT__'))
$output = $utf8.GetString([Convert]::FromBase64String('__PATH__'))
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voices = @($synth.GetInstalledVoices() | Where-Object {
  $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'tr-TR'
})
if ($voices.Count -eq 0) { throw 'NO_TR_TR_VOICE' }
$female = @($voices | Where-Object { $_.VoiceInfo.Gender.ToString() -eq 'Female' })
$chosen = if ($female.Count -gt 0) { $female[0] } else { $voices[0] }
$synth.SelectVoice($chosen.VoiceInfo.Name)
$synth.SetOutputToWaveFile($output)
$synth.Speak($text)
$synth.Dispose()
'''.replace("__TEXT__", text_b64).replace("__PATH__", path_b64)
        encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
        try:
            await asyncio.wait_for(asyncio.to_thread(subprocess.run,
                [powershell, "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                check=True, capture_output=True, timeout=self.timeout), timeout=self.timeout + 1)
            if not wav_path.is_file() or wav_path.stat().st_size < 44:
                raise RuntimeError("Windows speech synthesis returned no WAV")
            return wav_path
        except (subprocess.SubprocessError, asyncio.TimeoutError, OSError, RuntimeError) as exc:
            shutil.rmtree(temp_dir, ignore_errors=True)
            stderr = getattr(exc, "stderr", b"") or b""
            if isinstance(stderr, str):
                stderr = stderr.encode("utf-8", errors="replace")
            category = "tts_voice_missing" if b"NO_TR_TR_VOICE" in stderr else "tts_generation_failed"
            raise ProviderError("Windows'ta Türkçe sistem sesi üretilemedi. tr-TR TTS sesini kontrol edin.",
                retryable=False, category=category, failure_stage="tts_generation") from exc


def build_tts_provider(settings: Settings) -> TextToSpeechProvider:
    selected = settings.voice_tts_provider
    if selected == "mock":
        return MockTextToSpeechProvider()
    if selected == "linux_espeak" or (selected == "auto" and sys.platform.startswith("linux")):
        return LinuxEspeakTTSProvider(settings)
    if selected == "windows_sapi" or (selected == "auto" and sys.platform == "win32"):
        return WindowsSapiTTSProvider(settings)
    if selected == "macos_say" or (selected == "auto" and sys.platform == "darwin"):
        return MacOSSayTTSProvider(settings)
    raise ProviderError("Bu işletim sistemi için yerel Türkçe TTS sağlayıcısı yapılandırılmamış.",
        category="tts_not_configured", failure_stage="tts_configuration")


def audio_duration_seconds(path: Path) -> int:
    try:
        with wave.open(str(path), "rb") as audio:
            frames, rate = audio.getnframes(), audio.getframerate()
            if rate <= 0:
                raise ValueError("invalid sample rate")
            return max(1, (frames + rate - 1) // rate)
    except (wave.Error, EOFError) as exc:
        raise ValueError("Ses dosyası geçerli PCM WAV değil.") from exc
