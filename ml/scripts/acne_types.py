"""Shared definitions for the acne type notebooks (ml/notebooks/acne-types/).

Class ids here must match ml/models/acne_detector/model_card.md and the app.
"""
from __future__ import annotations

import re

# Order = class id in the exported model.
TADAA_CLASSES = ["komedo_terbuka", "komedo_tertutup", "papul", "pustul", "nodul_kista", "bekas"]

# Dataset label name (lower-case) -> Tadaa class. None = drop (not acne).
CLASS_MAP: dict[str, str | None] = {
    "open_comedo": "komedo_terbuka", "blackhead": "komedo_terbuka", "blackheads": "komedo_terbuka",
    "closed_comedo": "komedo_tertutup", "whitehead": "komedo_tertutup", "whiteheads": "komedo_tertutup",
    "papule": "papul", "papules": "papul",
    "pustule": "pustul", "pustules": "pustul",
    "nodule": "nodul_kista", "nodules": "nodul_kista", "cyst": "nodul_kista",
    "atrophic_scar": "bekas", "hypertrophic_scar": "bekas",
    "melasma": None, "nevus": None, "other": None,
}

_ACNE04 = re.compile(r"^(levle\d+_\d+)(?:_\d+)?$")


def source_face(dataset: str, file_name: str) -> str:
    """Id of the original face photo a file comes from. Files with the same id must stay in the same split.

    Roboflow renames files to "<original>_jpg.rf.<hash>.jpg".
    - acnescu:      "18_jpg.rf.…"            -> "acnescu:18"
    - acne_trainer: "levle2_144_1_jpg.rf.…"  -> "acne04:levle2_144"  (zoomed patches of ACNE04 faces;
                    a "_1" suffix is another patch of the same face)
    """
    stem = file_name.split("_jpg.rf.")[0]
    if dataset == "acne_trainer":
        match = _ACNE04.match(stem)
        return f"acne04:{match.group(1) if match else stem}"
    return f"{dataset}:{stem}"
