"""Offline neural speech with Piper. No cloud voice API is used."""
import os
import subprocess
import sys
from pathlib import Path

# One locked narrator per language. Extend this dict as you add real Piper voices.
VOICE_MAP = {
    "en": "en_US-norman-medium",
    # "sw": "sw_KE-someone-medium",  # add when the Piper Swahili model is installed
}
DEFAULT_LANGUAGE = "en"
VOICE_DIR = os.environ.get("PIPER_VOICE_DIR", "/app/voices")


class VoiceEngine:
    def __init__(self, rate=155, voice=None):
        lang = (voice or DEFAULT_LANGUAGE).lower()[:2]
        if lang not in VOICE_MAP:
            raise ValueError(
                f"No Piper voice configured for language '{lang}'. "
                f"Available: {sorted(VOICE_MAP)}. "
                f"Add a model to VOICE_MAP or change the lesson language."
            )
        self.language = lang
        self.voice = VOICE_MAP[lang]

    def synthesize(self, text, output_path):
        if not text.strip():
            raise ValueError("Cannot synthesize empty narration.")
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        command = [
            sys.executable, "-m", "piper", "-m", self.voice,
            "--data-dir", VOICE_DIR, "-f", str(output),
            "--length-scale", "1.1", "--sentence-silence", "0.3",
            "--", text,
        ]
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError("Piper failed: " + result.stderr[-1000:])
        return str(output)
