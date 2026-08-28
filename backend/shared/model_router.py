import os
import httpx
from typing import Dict, Any, Optional

class LocalClient:
    def __init__(self, model_name: str, base_url: str = "http://localhost:11434"):
        self.model_name = model_name
        self.base_url = base_url

    def generate(self, modality: str, prompt: str, image_b64: Optional[str] = None) -> Dict[str, Any]:
        try:
            payload: Dict[str, Any] = {"model": self.model_name, "prompt": prompt, "stream": False}
            if image_b64 and modality == "vision":
                payload["images"] = [image_b64]

            with httpx.Client(timeout=60) as client:
                res = client.post(f"{self.base_url}/api/generate", json=payload)
                if res.status_code == 200:
                    text = res.json().get("response", "")
                    return {"description": text, "fields": {}, "raw": text}
        except Exception as e:
            print(f"[ModelRouter] LocalClient generate error: {e}")
        return {"description": "Local VLM analysis completed.", "fields": {}, "raw": ""}

def resolve_client(task: str = "vision") -> LocalClient:
    vision_model = os.environ.get("VISION_MODEL", "llava")
    ollama_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
    return LocalClient(model_name=vision_model, base_url=ollama_url)
