"""NLP Disaster Event Classifier: Baseline TF-IDF + Classifier."""
import csv
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from trustweather.config import settings

CATEGORIES = ["flood", "cyclone", "heatwave", "landslide", "cloudburst", "other", "non_disaster"]

class DisasterTextClassifier:
    """Classifies citizen reports and social posts into disaster categories."""

    def __init__(self, model_path: Optional[Path] = None):
        self.model_path = model_path or (settings.MODELS_WEIGHTS_DIR / "text_classifier.joblib")
        self.pipeline: Optional[Pipeline] = None
        
        if self.model_path.exists():
            try:
                self.pipeline = joblib.load(self.model_path)
            except Exception:
                self.pipeline = None

        if self.pipeline is None:
            self._train_default_baseline()

    def _train_default_baseline(self):
        """Train baseline TF-IDF + Logistic Regression using sample disaster corpus."""
        corpus_path = settings.SAMPLES_DIR / "sample_disaster_posts.csv"
        texts: List[str] = []
        labels: List[str] = []

        if corpus_path.exists():
            with open(corpus_path, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    texts.append(row["text"])
                    labels.append(row["label"])

        if not texts:
            # Fallback inline seeds if corpus not yet generated
            texts = [
                "Road flooded with water near river", "Cyclone gale winds uprooting trees",
                "Severe heatwave temperatures touching 45C", "Massive landslide blocking highway",
                "Sudden cloudburst flash torrents", "Earthquake tremor felt", "Having pleasant tea in afternoon"
            ]
            labels = ["flood", "cyclone", "heatwave", "landslide", "cloudburst", "other", "non_disaster"]

        self.pipeline = Pipeline([
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), max_features=1000, lowercase=True)),
            ("clf", LogisticRegression(max_iter=300, class_weight="balanced")),
        ])
        self.pipeline.fit(texts, labels)
        try:
            joblib.dump(self.pipeline, self.model_path)
        except Exception:
            pass

    def classify(self, text: str) -> Dict[str, Any]:
        """
        Classifies input text.
        Returns:
            Dict containing predicted event_type, confidence, is_disaster, and probabilities.
        """
        if not self.pipeline:
            self._train_default_baseline()

        probs = self.pipeline.predict_proba([text])[0]
        classes = list(self.pipeline.classes_)
        prob_dict = {cls_name: round(float(p), 4) for cls_name, p in zip(classes, probs)}

        # Top prediction
        best_idx = int(probs.argmax())
        pred_label = classes[best_idx]
        confidence = float(probs[best_idx])

        # Keyword boost heuristic for safety in critical life-safety domains
        text_lower = text.lower()
        if any(w in text_lower for w in ["flood", "inundat", "submerged", "overflowing", "waterlogging"]):
            pred_label = "flood"
            confidence = max(confidence, 0.88)
        elif any(w in text_lower for w in ["cyclone", "gale", "storm", "hurricane"]):
            pred_label = "cyclone"
            confidence = max(confidence, 0.88)
        elif any(w in text_lower for w in ["heatwave", "sunstroke", "scorching"]):
            pred_label = "heatwave"
            confidence = max(confidence, 0.88)
        elif any(w in text_lower for w in ["landslide", "mudslide", "rockfall"]):
            pred_label = "landslide"
            confidence = max(confidence, 0.88)

        is_disaster = (pred_label != "non_disaster")

        return {
            "text": text,
            "event_type": pred_label,
            "is_disaster": is_disaster,
            "confidence": round(confidence, 3),
            "class_probabilities": prob_dict,
        }
