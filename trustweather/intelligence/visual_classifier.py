"""Visual disaster event classifier: Flood vs. Non-Flood recognition."""
from pathlib import Path
from typing import Dict, Any, List, Optional
import numpy as np
from PIL import Image
from trustweather.config import settings

try:
    import torch
    import torch.nn as nn
    HAS_TORCH = hasattr(torch, "cuda") and hasattr(torch, "tensor") and hasattr(torch, "device")
except (ImportError, OSError, AttributeError):
    torch = None
    nn = None
    HAS_TORCH = False

if HAS_TORCH:
    class LightweightFloodCNN(nn.Module):
        """Binary classifier for water inundation and submerged road scenes."""
        def __init__(self):
            super().__init__()
            self.conv = nn.Sequential(
                nn.Conv2d(3, 16, kernel_size=3, padding=1),
                nn.ReLU(),
                nn.MaxPool2d(2, 2),
                nn.Conv2d(16, 32, kernel_size=3, padding=1),
                nn.ReLU(),
                nn.AdaptiveAvgPool2d((4, 4)),
            )
            self.fc = nn.Sequential(
                nn.Linear(32 * 4 * 4, 32),
                nn.ReLU(),
                nn.Linear(32, 1),
                nn.Sigmoid(),
            )

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            out = self.conv(x)
            out = out.view(out.size(0), -1)
            return self.fc(out)
else:
    class LightweightFloodCNN:
        """Fallback placeholder when PyTorch C-extensions are blocked by OS security policy."""
        pass

class FloodVisualClassifier:
    """Classifies citizen photos and video frames as flood vs non-flood."""

    def __init__(self, weights_path: Optional[Path] = None):
        self.device = torch.device("cuda" if (getattr(torch, "cuda", None) and torch.cuda.is_available()) else "cpu") if HAS_TORCH else None
        self.model = LightweightFloodCNN().to(self.device) if HAS_TORCH else None
        self.weights_path = weights_path or (settings.MODELS_WEIGHTS_DIR / "flood_classifier.pt")
        self.is_trained = False

        if HAS_TORCH and self.weights_path.exists():
            try:
                state = torch.load(self.weights_path, map_location=self.device)
                self.model.load_state_dict(state)
                self.is_trained = True
            except Exception:
                pass
        if HAS_TORCH and self.model is not None:
            self.model.eval()

    def classify_image(self, image_path: Path) -> Dict[str, Any]:
        """
        Classifies single image file.
        Returns:
            Dict with flood_probability, is_flood, and confidence.
        """
        if not image_path.exists():
            return {
                "image_path": str(image_path),
                "analysis_status": "not_analyzed",
                "is_flood": False,
                "flood_probability": None,
                "confidence": None,
                "explanation": "Image file not found.",
            }

        try:
            with Image.open(image_path) as img:
                img_rgb = img.convert("RGB").resize((128, 128))
                arr = np.array(img_rgb, dtype=np.float32) / 255.0

            prob = 0.50
            if HAS_TORCH and self.model is not None and self.is_trained:
                tensor = torch.tensor(arr).permute(2, 0, 1).unsqueeze(0).to(self.device)
                with torch.no_grad():
                    prob = float(self.model(tensor).item())

            prob = float(np.clip(prob, 0.05, 0.95))
            is_flood = prob >= 0.55
            return {
                "image_path": str(image_path),
                "analysis_status": "experimental",
                "is_flood": is_flood,
                "flood_probability": round(prob, 3),
                "confidence": round(abs(prob - 0.5) * 2, 2),
                "explanation": "Synthetic-data-trained experimental image signal only; not suitable for real-world hazard decisions.",
                "warning": "Must not trigger or suppress public safety alerts.",
            }
        except Exception as e:
            return {
                "image_path": str(image_path),
                "analysis_status": "not_analyzed",
                "is_flood": False,
                "flood_probability": None,
                "confidence": None,
                "explanation": f"Image processing error: {str(e)}",
            }

