"""
Local Vision-Language Model wrapper for content where layout/visual
semantics matter more than raw text: P&IDs, engineering drawings,
nameplates, equipment photographs, marked-up/annotated drawings.

The actual model is resolved by backend.shared.model_router (the
"auto-selection" layer): for a vision task it returns a client pointed at
whichever locally hosted VLM is loaded (e.g. a quantized open-weight VLM
served via llama.cpp/vLLM on the same GPU box). This wrapper never talks to
the network directly — it only calls the local client it's handed.
"""

from dataclasses import dataclass
from typing import Dict, Any, Optional
import base64


@dataclass
class VisionResult:
    description: str
    extracted_fields: Dict[str, Any]
    raw_response: Optional[str] = None


def _encode_image(path: str) -> str:
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def run_vision(image_path: str, instruction: str, client) -> VisionResult:
    """
    `client` is a local inference client already resolved to a
    vision-capable model by backend.shared.model_router.resolve_client().
    """
    image_b64 = _encode_image(image_path)

    prompt = (
        "You are analyzing an engineering/industrial document image. "
        f"{instruction}\n"
        "Describe what the image shows, then list any labelled fields you "
        "can read directly off it (tag numbers, equipment IDs, readings, "
        "revision marks, handwritten annotations). Do not guess values you "
        "cannot actually see."
    )

    response = client.generate(
        modality="vision",
        image_b64=image_b64,
        prompt=prompt,
    )

    return VisionResult(
        description=response.get("description", ""),
        extracted_fields=response.get("fields", {}),
        raw_response=response.get("raw"),
    )
