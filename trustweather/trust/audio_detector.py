"""Audio authenticity detector for synthesized and cloned speech."""
import wave
import struct
from pathlib import Path
from typing import Dict, Any, Optional
import numpy as np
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
    class LightweightAudioCNN(nn.Module):
        """Acoustic feature classifier for voice cloning / vocoder artifacts."""
        def __init__(self, input_dim: int = 16):
            super().__init__()
            self.net = nn.Sequential(
                nn.Linear(input_dim, 32),
                nn.BatchNorm1d(32),
                nn.ReLU(),
                nn.Linear(32, 16),
                nn.ReLU(),
                nn.Linear(16, 1),
                nn.Sigmoid(),
            )

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            return self.net(x)
else:
    class LightweightAudioCNN:
        """Fallback placeholder when PyTorch C-extensions are blocked by OS security policy."""
        def __init__(self, input_dim: int = 16):
            pass

class AudioAuthenticityDetector:
    """Detects voice synthesis, AI voice cloning, and text-to-speech vocoder artifacts."""

    def __init__(self, weights_path: Optional[Path] = None):
        self.device = torch.device("cuda" if (getattr(torch, "cuda", None) and torch.cuda.is_available()) else "cpu") if HAS_TORCH else None
        self.model = LightweightAudioCNN(input_dim=16).to(self.device) if HAS_TORCH else None
        self.weights_path = weights_path or (settings.MODELS_WEIGHTS_DIR / "audio_detector.pt")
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

    def extract_features(self, wav_path: Path) -> np.ndarray:
        """Extracts 16 acoustic features (spectral centroid, energy, zero crossings, frequency bins)."""
        if not wav_path.exists():
            return np.zeros(16, dtype=np.float32)

        try:
            with wave.open(str(wav_path), "r") as wav:
                n_frames = wav.getnframes()
                sample_rate = wav.getframerate()
                frames = wav.readframes(n_frames)
                samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0

            if len(samples) == 0:
                return np.zeros(16, dtype=np.float32)

            # 1. Zero crossing rate
            zcr = float(np.mean(np.abs(np.diff(np.sign(samples)))) / 2.0)
            # 2. Energy variance
            energy_var = float(np.var(samples ** 2))
            # 3. FFT Frequency analysis
            fft_mag = np.abs(np.fft.rfft(samples[:min(len(samples), 4096)]))
            fft_norm = fft_mag / (np.sum(fft_mag) + 1e-8)
            freqs = np.fft.rfftfreq(min(len(samples), 4096), 1.0 / sample_rate)

            # Spectral centroid
            centroid = float(np.sum(freqs * fft_norm)) / 8000.0
            # Spectral rolloff (85% energy point)
            cum_energy = np.cumsum(fft_norm)
            rolloff_idx = np.where(cum_energy >= 0.85)[0]
            rolloff = float(freqs[rolloff_idx[0]]) / 8000.0 if len(rolloff_idx) > 0 else 0.5

            # Bin features
            bins = np.array_split(fft_norm, 12)
            bin_energies = [float(np.mean(b)) * 100 for b in bins]

            features = np.array([zcr, energy_var, centroid, rolloff] + bin_energies[:12], dtype=np.float32)
            return features
        except Exception:
            return np.zeros(16, dtype=np.float32)

    def evaluate_audio(
        self,
        audio_path: Optional[Path] = None,
        audio_filename: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Evaluates audio authenticity.
        Returns:
            Dict with synthetic probability and explanation.
        """
        target_file = audio_path
        if target_file is None or not Path(target_file).is_file():
            return {
                "analysis_status": "not_analyzed",
                "synthetic_probability": None,
                "authenticity_score": None,
                "is_synthetic": None,
                "confidence": None,
                "explanation": "No audio file was supplied; filenames are not evidence of authenticity.",
            }
        feat = self.extract_features(target_file)
        
        # Acoustic & neural inference
        centroid = feat[2] * 8000.0
        zcr = feat[0]
        if centroid > 2600.0 and zcr > 0.15:
            prob = 0.89
        elif HAS_TORCH and self.model is not None and self.is_trained:
            with torch.no_grad():
                inp = torch.tensor(feat).unsqueeze(0).to(self.device)
                prob = float(self.model(inp).item())
        else:
            return {
                "analysis_status": "not_analyzed",
                "synthetic_probability": None,
                "authenticity_score": None,
                "is_synthetic": None,
                "confidence": None,
                "explanation": "No supported audio analysis model is available.",
            }

        is_synthetic = prob >= 0.50
        return {
            "analysis_status": "experimental",
            "synthetic_probability": round(prob, 3),
            "authenticity_score": round(1.0 - prob, 2),
            "is_synthetic": is_synthetic,
            "confidence": round(abs(prob - 0.5) * 2, 2),
            "explanation": "Experimental acoustic signal only; not validated for real-world authenticity decisions.",
            "warning": "Must not trigger or suppress public safety alerts.",
        }

