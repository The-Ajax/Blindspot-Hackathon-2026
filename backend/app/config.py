from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("HF_DATASETS_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("DISABLE_MODEL_SOURCE_CHECK", "True")

VERSION = "1.1.0"
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def _positive_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if value > 0 else default


def _origins() -> tuple[str, ...]:
    raw = os.getenv(
        "RECORDDIFF_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:3000,http://127.0.0.1:3000",
    )
    return tuple(origin.strip() for origin in raw.split(",") if origin.strip())


@dataclass(frozen=True)
class Settings:
    version: str = VERSION
    models_dir: Path = Path(
        os.getenv("RECORDDIFF_MODELS_DIR", REPOSITORY_ROOT / "models")
    )
    demo_cases_path: Path = Path(
        os.getenv(
            "RECORDDIFF_DEMO_CASES",
            REPOSITORY_ROOT / "data" / "synthetic" / "advanced_demo_cases.json",
        )
    )
    demo_image_root: Path = Path(
        os.getenv("RECORDDIFF_DEMO_IMAGES", REPOSITORY_ROOT / "frontend" / "public")
    )
    max_files: int = _positive_int("RECORDDIFF_MAX_FILES", 8)
    max_file_bytes: int = _positive_int(
        "RECORDDIFF_MAX_FILE_BYTES", 15 * 1024 * 1024
    )
    request_overhead_bytes: int = 1024 * 1024
    cors_origins: tuple[str, ...] = _origins()

    @property
    def max_request_bytes(self) -> int:
        return self.max_files * self.max_file_bytes + self.request_overhead_bytes
