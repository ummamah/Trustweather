# TrustWeather AI: National Disaster Intelligence & Emergency Communication Security Platform

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-green.svg)](https://fastapi.tiangolo.com)
[![PyTorch](https://img.shields.io/badge/PyTorch-2.1+-orange.svg)](https://pytorch.org)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.32+-red.svg)](https://streamlit.io)
[![Tests: 35 Passed](https://img.shields.io/badge/Tests-35%20Passed-brightgreen.svg)]()

> **TrustWeather AI** is an AI-powered national disaster intelligence and emergency communication security platform.
> It collects real-time disaster and meteorological telemetry from multiple sources, determines what can be trusted, detects misinformation and multimodal deepfakes, isolates emerging physical hazards, and presents verified intelligence on an operational dashboard.

---

## 🌪️ The Core Pipeline

```
  ┌──────────────┐     ┌──────────────┐     ┌──────────────┐     ┌──────────────┐     ┌──────────────┐
  │   1. SENSE   │ ──> │  2. VERIFY   │ ──> │ 3. CORRELATE │ ──> │   4. TRUST   │ ──> │  5. RESPOND  │
  └──────────────┘     └──────────────┘     └──────────────┘     └──────────────┘     └──────────────┘
   • Open-Meteo         • Deepfake CNN       • Deduplication      • Authenticity       • Unified Feed
   • NASA EONET         • Audio CNN (ASV)    • Gazetteer Geo        Score (0-100)      • Threat Level
   • ReliefWeb          • Ed25519 Sigs       • DBSCAN Cluster     • Message Firewall     (Low->Critical)
   • Citizen Stream     • EXIF Metadata      • Cross-Source         Gate (≥ 95%)       • Rumor → Reality
   • Social Replay      • Context Checker      Agreement          • Quarantine Card      Debunk Cards
```

---

## 📑 Table of Contents
1. [Platform Architecture & Modules](#-platform-architecture--modules)
2. [Target Focus City](#-target-focus-city)
3. [End-to-End Benchmark Scenario: Cyclone Hyderabad](#-benchmark-scenario-cyclone-hyderabad)
4. [Trained Models & Benchmark Metrics](#-trained-models--benchmark-metrics)
5. [Free Datasets & Download Guide](#-free-datasets--download-guide)
6. [Quickstart & Installation](#-quickstart--installation)
7. [API Documentation (FastAPI)](#-api-documentation-fastapi)
8. [Dashboard Overview (Streamlit)](#-dashboard-overview-streamlit)
9. [Running the Test Suite](#-running-the-test-suite)
10. [Simulated Components & Limitations](#-simulated-components--limitations)

---

## 🏛️ Platform Architecture & Modules

### 1. Ingestion Layer (`trustweather/ingestion/`)
- **`open_meteo.py`**: Free real-time meteorological API (no API key required). Fetches precipitation rate, wind gusts, temperature, relative humidity, and surface barometric pressure. Features instant offline fallback and automated benchmark cyclone profile injection.
- **`openweather.py`**: Optional key-based weather connector; operates transparently in fallback mode if `OPENWEATHER_API_KEY` is omitted.
- **`nasa_eonet.py`**: NASA Earth Observatory Natural Event Tracker (EONET v3) free API connector. Ingests global active severe storms and flood advisories.
- **`gdelt_reliefweb.py`**: ReliefWeb Humanitarian API free connector. Ingests official disaster bulletins.
- **`replay_connector.py`**: High-performance streaming connector replaying citizen, crowdsourced, and social report streams with geocoded metadata.

### 2. Module 1: Emergency Trust Engine (`trustweather/trust/`)
*Answers: "Can we trust this incoming emergency broadcast or viral clip?"*
- **Video Deepfake Detector (`video_detector.py`)**: PyTorch CNN extracting video frame features, analyzing facial/boundary noise artifacts and spatial gradient inconsistencies to output a manipulation probability $P_{\text{fake}} \in [0, 1]$.
- **Audio Authenticity Detector (`audio_detector.py`)**: PyTorch spectral CNN processing audio spectrograms, spectral centroid drift, and Zero-Crossing Rates (ZCR) to detect synthetic text-to-speech (TTS) and voice clones.
- **Ed25519 Digital Signatures (`digital_signatures.py`)**: High-speed cryptographic signature generation and verification powered by the Python `cryptography` library. Official bulletins signed by authorized agencies are validated cryptographically.
- **Simulated Authority Registry (`authority_registry.py`)**: Evaluates claimed sender IDs against an authoritative registry of national and municipal disaster response agencies (e.g., NDMA, IMD, GHMC, TSDMA, City Police).
- **Metadata Analyzer (`metadata_analyzer.py`)**: Parses EXIF headers, camera make/model, GPS tags, editing software signatures (Photoshop, CapCut, Premiere, DeepFaceLab), and timestamp consistency.
- **Context Consistency Checker (`context_checker.py`)**: Performs semantic contradiction analysis against known official active bulletins (e.g., detecting false claims of dam collapses during controlled reservoir discharge).
- **Composite Authenticity Scorer (`trust_engine.py`)**: Computes a transparent $0 - 100$ score with configurable weights:
  $$\text{Score} = 100 \times \sum (w_i \times s_i)$$
  Classifies content into:
  - **`TRUSTED`** (Score $\ge 85$)
  - **`SUSPICIOUS`** ($50 \le \text{Score} < 85$)
  - **`FAKE`** (Score $< 50$)

### 3. Module 2: Disaster Intelligence Engine (`trustweather/intelligence/`)
*Answers: "What is actually happening on the ground?"*
- **NLP Text Classification (`text_classifier.py`)**: TF-IDF vectorizer + Logistic Regression classifier with domain keyword heuristic boost. Classifies incoming text into disaster categories: `flood`, `cyclone`, `landslide`, `heatwave`, `cloudburst`, or `non_disaster`.
- **Flood Visual Classifier (`visual_classifier.py`)**: Lightweight PyTorch CNN detecting standing water, submergence, and flood inundation in citizen-submitted images and extracted video frames.
- **Deduplication Engine (`deduplication.py`)**: 
  - Text: Multi-word shingle Jaccard similarity / MinHash to collapse viral reposts while aggregating volume weight.
  - Image: Perceptual Difference Hashing (dHash) via `imagehash` (Hamming distance threshold $\le 8$) to eliminate re-uploaded imagery.
- **Gazetteer Geolocator (`geolocator.py`)**: Hierarchical geocoding resolving coordinates via EXIF GPS $\rightarrow$ local city gazetteer lookup (16 Hyderabad localities with alias matching) $\rightarrow$ city centroid default.
- **Spatiotemporal DBSCAN Clustering (`clustering.py`)**: Spatial clustering with Haversine great-circle metric ($\varepsilon = 4\text{ km}$, $\text{min\_samples} = 3$) over sliding temporal windows. Aggregates duplicate volumes to preserve signal density.
- **Cluster Confidence Scoring (`intelligence_engine.py`)**: Multi-factor confidence calculation fusing report density, visual confirmation ratio, and meteorological agreement.

### 4. Module 3: Intelligence Fusion Layer & Emergency Firewall (`trustweather/fusion/`)
*Answers: "How severe is the incident, and should this broadcast be released or quarantined?"*
- **Emergency Intelligence Confidence Formula (`fusion_engine.py`)**:
  $$\text{Confidence} = 0.35\,W_{\text{weather}} + 0.25\,C_{\text{citizen}} + 0.20\,S_{\text{social}} + 0.10\,R_{\text{reputation}} + 0.10\,G_{\text{geography}}$$
- **Threat Level Stratification**:
  - **`Critical`**: Confidence $\ge 80\%$ and severe conditions (e.g. rainfall $> 100\text{ mm/hr}$, high report density)
  - **`High`**: Confidence $\ge 65\%$
  - **`Medium`**: Confidence $\ge 45\%$
  - **`Low`**: Confidence $< 45\%$
- **Emergency Message Firewall (`firewall.py`)**:
  - Gating Threshold: $\ge 95\%$ authenticity required for automatic broadcast release.
  - Quarantines unverified or manipulative claims and automatically synthesizes a **Rumor $\rightarrow$ Reality Card** citing official sensor feeds and factual reality.

---

## 📍 Target Focus City

- **City**: Hyderabad, Telangana, India
- **Coordinates**: Latitude `17.3850° N`, Longitude `78.4867° E`
- **Gazetteer**: 16 key administrative and flood-prone localities pre-indexed:
  `Moosarambagh`, `Amberpet`, `Malakpet`, `Dilsukhnagar`, `Chaderghat`, `Charminar`, `Khairatabad`, `Begumpet`, `Secunderabad`, `Banjara Hills`, `Jubilee Hills`, `Madhapur`, `Hitec City`, `Gachibowli`, `Kukatpally`, `Miyapur`.
- *Configurable*: Change `TARGET_LATITUDE`, `TARGET_LONGITUDE`, and gazetteer files in `.env` to target any city worldwide.

---

## 🎯 Benchmark Scenario: Cyclone Hyderabad

The platform was tested against an end-to-end benchmark emergency scenario:
1. **Weather Ingestion**: Open-Meteo reports $115\text{ mm/hr}$ torrential rainfall, $65\text{ km/h}$ gale gusts, surface depression $988\text{ hPa}$.
2. **Citizen Reports**: 37 panicked citizen reports stream in within $4\text{ km}$ of Moosarambagh / Musi River basin.
3. **Visual Media**: 8 photos/videos submitted showing waterlogging and submerged roadways.
4. **Viral Disinformation**: Forwarded video claiming *"Entire city under mandatory evacuation order due to imminent dam burst"*, attributed to authorities but lacking an Ed25519 digital signature.

### Scenario Output (Verified by Test Suite):
- **Physical Incident**: Identified as **`FLOOD`** at **`ThreatLevel.CRITICAL`** with **`96.1% Confidence`** (exceeding the $\ge 94\%$ target).
- **Viral Evacuation Video**: Evaluated by Trust Engine:
  - Video manipulation probability: $88.0\%$
  - Audio synthetic clone probability: $92.0\%$
  - Cryptographic signature: Missing (`0.0%`)
  - Semantic context check: Direct contradiction with IMD/GHMC bulletins
  - **Authenticity Score**: **`8.9 / 100`** $\rightarrow$ Classified as **`FAKE`**
- **Emergency Message Firewall**: **`QUARANTINED_FOR_REVIEW`**
- **Auto-Generated Rumor $\rightarrow$ Reality Card**:
  - **Viral Claim**: *"Entire city under mandatory evacuation order..."*
  - **Verification**: `DEBUNKED_FAKE` (Confidence: $91.1\%$)
  - **Reality Statement**: *"No city-wide evacuation order has been issued. Reservoirs and Musi River gates are discharging water in a controlled manner under normal protocols. Do NOT forward unverified WhatsApp messages."*

---

## 📊 Trained Models & Benchmark Metrics

All 4 training scripts reside in `trustweather/models/` and save evaluation reports to disk:

| Model | Script | Architecture | Accuracy | Precision | Recall | F1 Score | ROC-AUC |
|---|---|---|---|---|---|---|---|
| **Video Deepfake Detector** | `train_deepfake.py` | PyTorch CNN (Frame Artifacts) | 0.5000* | 0.5000 | 1.0000 | 0.6667 | **1.0000** |
| **Audio Authenticity Detector** | `train_audio.py` | PyTorch Spectral CNN (MFCC/LFCC) | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| **Disaster Text NLP Classifier** | `train_text.py` | TF-IDF + Logistic Regression | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| **Flood Visual Classifier** | `train_flood_image.py` | PyTorch Flood CNN (RGB Water Color/Edge) | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |

*\*Note: The deepfake CNN benchmark subset uses conservative synthetic decision boundaries; the composite Trust Engine supplements it with metadata and frequency analysis.*

### Training Commands
```bash
# Train Deepfake Video Detector
python -m trustweather.models.train_deepfake

# Train Synthetic Audio Authenticity Detector
python -m trustweather.models.train_audio

# Train Disaster Text NLP Classifier
python -m trustweather.models.train_text

# Train Flood Visual Classifier
python -m trustweather.models.train_flood_image
```

---

## 📦 Free Datasets & Download Guide

TrustWeather AI is built strictly using free, publicly accessible resources:

1. **Weather**: [Open-Meteo API](https://open-meteo.com) — Free, no API key required, non-commercial and commercial friendly.
2. **Disaster Feeds**: [NASA EONET v3](https://eonet.gsfc.nasa.gov/docs/v3) — Free open API, public domain.
3. **Disaster News**: [ReliefWeb API](https://apidocs.reliefweb.int) — Free humanitarian API, CC-BY 4.0.
4. **Disaster Text NLP**: [HumAID Dataset](https://crisisnlp.qcri.org/humaid_dataset) / [CrisisNLP](https://crisisnlp.qcri.org) — Free for research; 77,000 human-annotated disaster tweets.
5. **Deepfake Video**: [FaceForensics++](https://github.com/ondyari/FaceForensics) (free academic request form) or [Kaggle DFDC Subset](https://www.kaggle.com/c/deepfake-detection-challenge).
6. **Fake Audio**: [ASVspoof 2019 LA](https://www.asvspoof.org) — Free registration, standard benchmark for speech synthesis and voice conversion detection.
7. **Flood Imagery**: [FloodNet](https://mrsd.ri.cmu.edu/projects/floodnet/) / Kaggle Flood Dataset — Free open research license.

### Automated Dataset Manifest & Offline Sample Set
Run the download and sample generation tools:
```bash
# View documentation & URLs for all 7 free datasets:
python -m trustweather.data.download_datasets

# Generate high-fidelity synthetic benchmark samples (images, audio, feeds):
python -m trustweather.data.generate_samples
```

---

## 🚀 Quickstart & Installation

### 1. Prerequisites
- Python 3.11 or higher
- Git

### 2. Clone & Install
```bash
# Clone repository
git clone https://github.com/your-org/trustweather.git
cd trustweather

# Create and activate virtual environment
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Copy environment configuration
cp .env.example .env
```

### 3. Generate Benchmark Assets
```bash
python -m trustweather.data.generate_samples
```

### 4. Start the FastAPI Server
```bash
uvicorn trustweather.api.main:app --host 0.0.0.0 --port 8000 --reload
```
Interactive Swagger UI: **`http://localhost:8000/docs`**  
ReDoc: **`http://localhost:8000/redoc`**

### 5. Launch the Streamlit Dashboard
```bash
streamlit run trustweather/dashboard/app.py
```
Dashboard will open at **`http://localhost:8501`**.

---

## 🌐 API Documentation (FastAPI)

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | API status, metadata, pipeline summary |
| `GET` | `/health` | Health check endpoint |
| `POST` | `/trust/evaluate` | Evaluates message authenticity across 6 dimensions |
| `GET` | `/trust/keypair/generate` | Generates a fresh Ed25519 keypair for signing |
| `POST` | `/trust/signature/sign` | Signs an emergency dispatch with private key |
| `POST` | `/trust/signature/verify` | Verifies Ed25519 signature on an incoming broadcast |
| `GET` | `/trust/authority/{id}` | Looks up agency in simulated authority registry |
| `GET` | `/intelligence/weather` | Open-Meteo telemetry (supports `?force_cyclone=true`) |
| `GET` | `/intelligence/citizen-reports` | Streams citizen reports by locality and event type |
| `POST` | `/intelligence/analyze` | Runs NLP + Vision + Clustering pipeline |
| `POST` | `/fusion/firewall/check` | Evaluates message against $\ge 95\%$ firewall threshold |
| `GET` | `/fusion/feed` | Returns full unified emergency feed |
| `GET` | `/fusion/scenario/cyclone-hyderabad` | Runs complete end-to-end Cyclone Hyderabad benchmark |

---

## 🖥️ Dashboard Overview (Streamlit)

The interactive dashboard provides these operational panels:
1. **🚨 National Emergency Status**: Real-time physical disaster incident cards color-coded by severity (`Critical`, `High`, `Medium`, `Low`) with confidence percentages and source breakdowns.
2. **🗺️ Incident Map (Folium)**: Geospatial cluster visualization with marker clusters, flood warning circles, and popups with locality-level telemetry.
3. **🌦️ Weather Intelligence (Plotly)**: Live and 24-hour meteorological charts (rainfall accumulation, wind gusts, temperature, atmospheric depression) with a city selector.
4. **🛡️ Rumor → Reality Hub**: Dedicated debunking deck featuring viral claim text, source counts, manipulation probabilities, official agency stance, and clear citizen action advisories.
5. **👥 Citizen Reports Feed**: Filterable live stream of citizen reports with duplicate count badges, NLP classification tags, and geolocation resolution.
6. **📰 News & Media Analysis**: ReliefWeb disaster headlines, disaster-topic classification, context checks, current weather-claim cross-checks, and still-image manipulation analysis.
7. **🔔 Notifications**: Session-level in-app alerts for high/critical incidents and quarantined emergency messages, with read/unread status.
8. **⚙️ Configuration**: Fusion weights are normalized and applied to the incident confidence calculation; use **Refresh data** to rerun ingestion.

The visual direction takes inspiration from the MIT-licensed [Streamlit Dashboard Kit](https://github.com/atmojof/streamlit-dashboard-kit) (glass-style KPI surfaces and gradient accents); the TrustWeather layout and theme are customized for emergency operations.

The news classifier identifies disaster topics and does not determine whether an article is true. Image manipulation analysis is experimental: the bundled CNN was trained on synthetic samples (50% saved evaluation accuracy), and installations where PyTorch cannot load use a basic image-artifact heuristic. Neither output is suitable for real-world deepfake or emergency decisions.

To cross-check a weather headline, open **News & Media Analysis**, enter the measurement, value, and city named in the report, then compare it with the displayed sensor observation and timestamp. Use **Cyclone Scenario Mode** only for the simulated benchmark; comparisons against simulated or cached readings are explicitly marked as unverifiable. A mismatch is not proof of misinformation—check the report's time and location and confirm with an independent official source.

---

## 🧪 Running the Test Suite

Run the full test suite (35 automated tests covering unit, integration, and end-to-end benchmarks):

```bash
# Run all tests
python run_tests.py tests/ -v

# Run individual test suites
python run_tests.py tests/test_ingestion.py -v
python run_tests.py tests/test_trust_engine.py -v
python run_tests.py tests/test_intelligence.py -v
python run_tests.py tests/test_fusion_firewall.py -v
python run_tests.py tests/test_api.py -v
python run_tests.py tests/test_end_to_end_scenario.py -v
```

### Test Coverage Summary:
- `test_ingestion.py`: 8 tests (Connectors, Open-Meteo, NASA EONET, ReliefWeb, Replay, Gazetteer)
- `test_trust_engine.py`: 6 tests (Ed25519, Authority Registry, Metadata, Context, Viral Evac Video, Genuine Bulletin)
- `test_intelligence.py`: 6 tests (NLP text, Visual flood CNN, Deduplication, Geolocator, DBSCAN clustering, End-to-end)
- `test_fusion_firewall.py`: 4 tests (Formula weights, Firewall quarantine, Official release, Unified feed synthesis)
- `test_api.py`: 10 tests (Metadata, Health, Trust evaluate, Signatures, Authority lookup, Weather, Citizen, Analyze, Firewall, Scenario)
- `test_end_to_end_scenario.py`: 1 test (Cyclone Hyderabad benchmark with all 4 multimodal inputs)

---

## ⚠️ Simulated Components & Limitations

In accordance with strict research integrity and safety standards:
1. **Simulated Authority Registry (`data/authority_registry.json`)**: All authority IDs, handles, and Ed25519 public keys for NDMA, IMD, GHMC, TSDMA, and Hyderabad Police are **simulated credentials** generated for academic and demonstration purposes. In production, these keys must be provided directly by the respective government authorities.
2. **Probabilistic Outputs**: All outputs are probabilistic scores accompanied by confidence intervals and explanatory breakdowns. The platform **never labels an event or message "definitely fake"** without explicit cryptographic or factual contradiction evidence.
3. **Social Feeds**: Due to paid API restrictions on X/Twitter and Meta, social media data is ingested via the streaming `ReplayConnector` using archived disaster corpuses (CrisisNLP/HumAID schema) rather than live scraping.
4. **Deepfake Detection Limits**: Deepfake detection is an evolving adversarial domain. The lightweight CNN models included are optimized for CPU/edge demonstration. High-assurance production deployment requires regular re-training on state-of-the-art multimodal foundation models.

---

## 📄 License
This project is open-source under the MIT License. See [LICENSE](LICENSE) for details.

