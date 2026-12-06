from __future__ import annotations

import sys
import wave
from pathlib import Path

import pytest

from app.config import Settings
from app.providers.base import ProviderError
from app.providers.speech import LinuxEspeakTTSProvider


@pytest.mark.asyncio
async def test_linux_espeak_provider_generates_and_validates_wav(tmp_path: Path, monkeypatch) -> None:
    fake = tmp_path / "fake-espeak"
    fake.write_text(
        "#!" + sys.executable + "\n"
        "import json, pathlib, sys, wave\n"
        "(pathlib.Path(__file__).parent / 'args.json').write_text(json.dumps(sys.argv[1:]))\n"
        "out = pathlib.Path(sys.argv[sys.argv.index('-w') + 1])\n"
        "with wave.open(str(out), 'wb') as wav:\n"
        " wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(16000); wav.writeframes(b'\\x01\\x00' * 800)\n"
    )
    fake.chmod(0o755)
    monkeypatch.setattr("app.providers.speech.shutil.which", lambda name: str(fake) if name == "espeak-ng" else None)
    text = "Türkçe merhaba; touch /tmp/not-created"
    path = await LinuxEspeakTTSProvider(Settings(voice_tts_espeak_voice="tr+f2")).synthesize(text)
    with wave.open(str(path), "rb") as wav:
        assert wav.getnframes() == 800
    import json
    args = json.loads((tmp_path / "args.json").read_text())
    assert args[-1] == text


@pytest.mark.asyncio
async def test_linux_espeak_provider_reports_missing_engine(monkeypatch) -> None:
    monkeypatch.setattr("app.providers.speech.shutil.which", lambda _name: None)
    provider = LinuxEspeakTTSProvider(Settings())
    with pytest.raises(ProviderError) as error:
        await provider.synthesize("merhaba")
    assert error.value.category == "tts_not_configured"
