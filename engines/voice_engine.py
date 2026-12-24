"""Offline neural speech with Piper. No cloud voice API is used."""
import os
import subprocess
import sys
from pathlib import Path

VOICES = {"en": "en_US-ljspeech-medium", "sw": "sw_CD-lanfrica-medium"}
VOICE_DIR = os.environ.get("PIPER_VOICE_DIR", "/app/voices")


class VoiceEngine:
    def __init__(self, rate=155, voice=None):
        self.voice = VOICES.get(voice or "en", VOICES["en"])

    def synthesize(self, text, output_path):
        if not text.strip():
            raise ValueError("Cannot synthesize empty narration.")
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        command = [sys.executable, "-m", "piper", "-m", self.voice,
                   "--data-dir", VOICE_DIR, "-f", str(output),
                   "--length-scale", "1.1", "--sentence-silence", "0.3",
                   "--", text]
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError("Piper failed: " + result.stderr[-1000:])
        return str(output)
