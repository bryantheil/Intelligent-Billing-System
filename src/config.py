from pathlib import Path
from dotenv import load_dotenv
import os
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]  # project root (folder that contains src/)
load_dotenv(ROOT / ".env")

def get_env(name: str, default: Optional[str] = None) -> Optional[str]:
    keys = [name, name.upper(), name.lower()]
    seen = set()
    for key in keys:
        if key in seen:
            continue
        seen.add(key)
        value = os.getenv(key)
        if value is not None:
            return value
    return default
