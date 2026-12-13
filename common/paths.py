"""Where large files live: outside the project, so OneDrive does not sync them."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(
    os.getenv("TUTORIAL_DATA_DIR")
    or Path(os.getenv("LOCALAPPDATA") or Path.home() / ".cache") / "livekit-tutorial"
)
MODELS_DIR = DATA_DIR / "models"
PIPER_DIR = MODELS_DIR / "piper"
WHISPER_DIR = MODELS_DIR / "whisper"
TRACES_DIR = ROOT / "traces"
