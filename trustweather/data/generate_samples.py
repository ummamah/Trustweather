"""High-fidelity synthetic dataset and benchmark scenario generator.
Clearly labeled: ALL GENERATED SAMPLES ARE FOR BENCHMARK AND RESEARCH DEMO PURPOSES.
"""
import csv
import json
import math
import wave
import struct
from pathlib import Path
from typing import Dict, List, Any
from PIL import Image, ImageDraw
from trustweather.config import settings

def generate_citizen_reports_stream() -> Path:
    """
    Generates realistic citizen and social reports for Hyderabad,
    including 37 clustered reports in Moosarambagh / Musi River basin.
    """
    samples_dir = settings.SAMPLES_DIR
    samples_dir.mkdir(parents=True, exist_ok=True)
    out_file = samples_dir / "citizen_reports_stream.json"

    reports = []
    
    # 1. 37 Clustered Flooding Reports in Musi River / Moosarambagh (within ~4 km radius)
    musi_base_lat = 17.3712
    musi_base_lon = 78.5085
    
    flood_phrases = [
        "Water level rising dangerously near Moosarambagh causeway! Road completely submerged.",
        "Musi river overflowing near Chaderghat bridge. Cars getting stuck in flood water.",
        "Severe waterlogging at Moosarambagh bridge, water up to knee level. Avoid this route!",
        "Emergency: Storm drain overflowing, 3 feet of water on the main road in Moosarambagh.",
        "Flooding on Moosarambagh road, vehicles stranded, please send rescue boat or DRF team.",
        "Heavy inundation near Musi river basin, water entered residential basements.",
        "Traffic halted at Moosarambagh causeway, Musi water rushing over the bridge railing.",
        "Waterlogging worsening at Malakpet-Moosarambagh junction. Completely blocked.",
        "Flash flood warning: Musi river discharge increased, Moosarambagh bridge closed.",
        "Cars submerged near Moosarambagh old bridge, people climbing on roofs."
    ]

    for i in range(1, 38):
        # Scatter within ~0.025 degrees (~2.7 km radius)
        angle = (i * 2 * math.pi) / 37
        radius = 0.005 + (0.015 * ((i * 7) % 11) / 10.0)
        lat = round(musi_base_lat + radius * math.sin(angle), 5)
        lon = round(musi_base_lon + radius * math.cos(angle), 5)
        
        text = flood_phrases[i % len(flood_phrases)] + f" (Report #{i})"
        reports.append({
            "report_id": f"CIT_HYD_FL_{i:03d}",
            "source_type": "citizen_app" if i % 2 == 0 else "social_post",
            "username": f"hyd_citizen_{1000 + i}",
            "timestamp": f"2026-11-03T05:{30 + (i % 25):02d}:00Z",
            "locality": "Moosarambagh",
            "coordinates": {"latitude": lat, "longitude": lon},
            "text": text,
            "has_media": (i <= 8),  # First 8 reports include flood video/image frames
            "media_ref": f"flood_frame_{i}.jpg" if i <= 8 else None,
            "event_type": "flood",
            "verified_sender": False,
            "is_simulated": True,
        })

    # 2. Control/Normal reports from other parts of Hyderabad
    control_reports = [
        ("CIT_CTRL_01", "Banjara Hills", 17.4156, 78.4350, "Heavy rain on Road No 12 Banjara Hills, but water is draining steadily.", "cyclone"),
        ("CIT_CTRL_02", "Begumpet", 17.4447, 78.4664, "Puddle forming under Begumpet flyover, traffic slow but moving.", "flood"),
        ("CIT_CTRL_03", "Charminar", 17.3616, 78.4747, "Continuous drizzle around Charminar market. No inundation so far.", "other"),
        ("CIT_CTRL_04", "HITEC City", 17.4474, 78.3762, "Gusty winds near Cyber Towers, tree branch fell on side walk.", "cyclone"),
        ("CIT_CTRL_05", "Secunderabad", 17.4399, 78.4983, "Train running normally from Secunderabad station despite heavy rain.", "non_disaster"),
    ]
    for rep_id, loc, lat, lon, txt, ev in control_reports:
        reports.append({
            "report_id": rep_id,
            "source_type": "social_post",
            "username": f"user_{rep_id.lower()}",
            "timestamp": "2026-11-03T05:45:00Z",
            "locality": loc,
            "coordinates": {"latitude": lat, "longitude": lon},
            "text": txt,
            "has_media": False,
            "media_ref": None,
            "event_type": ev,
            "verified_sender": False,
            "is_simulated": True,
        })

    with open(out_file, "w", encoding="utf-8") as f:
        json.dump({"total_reports": len(reports), "is_simulated": True, "reports": reports}, f, indent=2)
    return out_file

def generate_disaster_nlp_corpus() -> Path:
    """Generates labeled disaster text dataset for training and baseline evaluation."""
    samples_dir = settings.SAMPLES_DIR
    out_file = samples_dir / "sample_disaster_posts.csv"

    data = [
        # flood
        ("Major flooding reported at Moosarambagh causeway. Water reached waist level.", "flood"),
        ("Road completely submerged in water, cars floating near Musi river basin.", "flood"),
        ("Flash flood inundates low lying areas in Hyderabad. Rescue boats deployed.", "flood"),
        ("Drainage water overflowing into homes in Malakpet and Moosarambagh.", "flood"),
        ("Streets turned into rivers in Begumpet rasoolpura nala overflow.", "flood"),
        ("Severe waterlogging on highway, traffic stranded for 4 hours.", "flood"),
        ("Underpass flooded up to 6 feet, car trapped under bridge.", "flood"),
        ("River overflow breach warning issued for downstream villages.", "flood"),
        # cyclone
        ("Severe cyclonic storm approaching coast with 100 kmph gale winds.", "cyclone"),
        ("Cyclone alert: heavy gales uprooted electric poles and giant trees.", "cyclone"),
        ("Met department warns of cyclonic depression over Bay of Bengal.", "cyclone"),
        ("High velocity winds blowing away tin roofs across coastal belt.", "cyclone"),
        ("Cyclone landfall expected near AP coast, heavy rain warning.", "cyclone"),
        ("Extremely severe cyclone moving northwest with dangerous wind gusts.", "cyclone"),
        # heatwave
        ("Severe heatwave alert with temperatures touching 45 degrees Celsius.", "heatwave"),
        ("IMD warns residents to stay indoors between 12pm and 4pm due to sunstroke risk.", "heatwave"),
        ("Extreme dry heat conditions causing water shortage across the region.", "heatwave"),
        ("Dehydration cases surge as heatwave sets new temperature record.", "heatwave"),
        # landslide
        ("Massive landslide blocks national highway, debris falling from hillside.", "landslide"),
        ("Heavy rain triggers mudslide burying several vehicles on ghat road.", "landslide"),
        ("Boulders rolling down hill slope, road closed for safety.", "landslide"),
        ("Hill slope collapsed near tunnel entrance following incessant rain.", "landslide"),
        # cloudburst
        ("Cloudburst triggers sudden flash torrents in valley within minutes.", "cloudburst"),
        ("Extreme cloudburst event dumps 150mm rain in less than one hour.", "cloudburst"),
        ("Sudden cloudburst swept away makeshift stalls and vehicles.", "cloudburst"),
        # other
        ("Earthquake tremors felt across city buildings, residents evacuated.", "other"),
        ("Industrial chemical storage fire causes thick toxic smoke plume.", "other"),
        ("Building collapse reported after foundation weakened by heavy rain.", "other"),
        # non_disaster
        ("Beautiful weather today in Hyderabad, pleasant breeze and clouds.", "non_disaster"),
        ("Having tea and samosa while enjoying the monsoon rain outside.", "non_disaster"),
        ("Traffic is slow as usual during evening rush hour near Hitec City.", "non_disaster"),
        ("Great football match happening at stadium tonight, hopes are high.", "non_disaster"),
        ("New coffee shop opened in Jubilee Hills with amazing aesthetic vibes.", "non_disaster"),
        ("Software tech conference scheduled for this weekend at HICC.", "non_disaster"),
    ]

    with open(out_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["text", "label"])
        for txt, lbl in data:
            writer.writerow([txt, lbl])
            # replicate with minor variations to give adequate volume for training
            writer.writerow([f"Urgent update: {txt}", lbl])
            writer.writerow([f"Reports confirm {txt.lower()}", lbl])

    return out_file

def generate_sample_images() -> Path:
    """Generates synthetic flood and non-flood test image frames."""
    img_dir = settings.SAMPLES_DIR / "images"
    img_dir.mkdir(parents=True, exist_ok=True)

    # Generate 8 flood video frames (dominated by murky water, blue/brown, water level indicators)
    for i in range(1, 9):
        img = Image.new("RGB", (256, 256), color=(40, 75, 110))
        draw = ImageDraw.Draw(img)
        # Draw murky water layers and water ripple lines
        draw.rectangle([(0, 100), (256, 256)], fill=(60, 95, 130))
        for y in range(120, 250, 15):
            draw.line([(0, y), (256, y + 5 * (i % 3))], fill=(80, 120, 160), width=3)
        # Draw vehicle/roof top sticking out of water
        draw.rectangle([(80, 80), (180, 130)], fill=(120, 40, 40))
        draw.text((10, 10), f"FLOOD_FRAME_{i}_MusiRiver", fill=(255, 255, 255))
        img.save(img_dir / f"flood_frame_{i}.jpg", "JPEG")

    # Generate dry / non-flood images (asphalt, dry buildings, sunny)
    for j in range(1, 9):
        img = Image.new("RGB", (256, 256), color=(140, 175, 190))
        draw = ImageDraw.Draw(img)
        # Dry asphalt road
        draw.rectangle([(0, 150), (256, 256)], fill=(60, 60, 60))
        draw.line([(128, 160), (128, 256)], fill=(250, 220, 50), width=4)
        draw.text((10, 10), f"DRY_ROAD_FRAME_{j}", fill=(20, 20, 20))
        img.save(img_dir / f"dry_frame_{j}.jpg", "JPEG")

    return img_dir

def generate_sample_audio() -> Path:
    """Generates synthetic real and fake audio wave files for acoustic evaluation."""
    audio_dir = settings.SAMPLES_DIR / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    # 1. Real Speech Audio Simulation: Natural multi-harmonic frequencies with smooth amplitude envelope
    real_path = audio_dir / "official_announcement_real.wav"
    sample_rate = 16000
    duration_s = 2.0
    num_samples = int(sample_rate * duration_s)

    with wave.open(str(real_path), "w") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        frames = bytearray()
        for i in range(num_samples):
            t = float(i) / sample_rate
            # Harmonic voice format f0=140Hz with formant harmonics
            val = 0.5 * math.sin(2 * math.pi * 140 * t) + 0.3 * math.sin(2 * math.pi * 280 * t) + 0.2 * math.sin(2 * math.pi * 420 * t)
            # Natural modulation
            envelope = math.sin(math.pi * t / duration_s)
            sample = int(val * envelope * 16000)
            frames.extend(struct.pack("<h", max(-32768, min(32767, sample))))
        wav.writeframes(frames)

    # 2. Fake Audio Simulation: Synthetic robotic artifact with high-frequency noise & vocoder discontinuity
    fake_path = audio_dir / "evacuate_city_fake.wav"
    with wave.open(str(fake_path), "w") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        frames = bytearray()
        for i in range(num_samples):
            t = float(i) / sample_rate
            # Harsh buzz and phase discontinuity indicative of low-grade TTS vocoders
            buzz = 0.6 if ((i // 40) % 2 == 0) else -0.6
            vocoder_artifact = 0.3 * math.sin(2 * math.pi * 3200 * t)
            sample = int((buzz + vocoder_artifact) * 16000)
            frames.extend(struct.pack("<h", max(-32768, min(32767, sample))))
        wav.writeframes(frames)

    return audio_dir

def generate_benchmark_scenario_payloads() -> Dict[str, Path]:
    """Generates the viral evacuation fake message and official signed bulletin."""
    samples_dir = settings.SAMPLES_DIR

    # 1. The viral evacuation deepfake message (Malicious Broadcast)
    fake_payload = {
        "broadcast_id": "VIRAL_CLAIM_EVAC_HYD_2026",
        "sender_id": "Unknown_WhatsApp_Forward",
        "claimed_authority": "District Collector Hyderabad",
        "timestamp": "2026-11-03T05:50:00Z",
        "claim_text": "URGENT OFFICIAL ALERT: Immediate evacuation of the entire city of Hyderabad. All dams have collapsed. Move to high ground immediately!",
        "has_video": True,
        "video_filename": "collector_evacuate_deepfake.mp4",
        "audio_filename": "evacuate_city_fake.wav",
        "digital_signature_hex": None,  # No official Ed25519 signature
        "metadata": {
            "software": "Adobe Premiere Pro 2024 / DeepFaceLab",
            "device_model": "Unknown Virtual Device",
            "created_timestamp_mismatch": True,
            "gps_coordinates_present": False
        },
        "is_simulated": True,
        "intended_ground_truth": "FAKE"
    }
    fake_file = samples_dir / "viral_evacuation_video.json"
    with open(fake_file, "w", encoding="utf-8") as f:
        json.dump(fake_payload, f, indent=2)

    # 2. Genuine official emergency bulletin from NDMA / GHMC (Authentic Broadcast)
    genuine_payload = {
        "broadcast_id": "OFFICIAL_GHMC_BULLETIN_409",
        "sender_id": "GHMC_DISASTER",
        "claimed_authority": "GHMC_DISASTER",
        "timestamp": "2026-11-03T05:40:00Z",
        "claim_text": "GHMC Disaster Response: Musi River gates are operating normally under controlled discharge. Residents near Moosarambagh low bridge requested to avoid causeway. No city-wide evacuation has been ordered.",
        "has_video": False,
        "audio_filename": "official_announcement_real.wav",
        "digital_signature_hex": "c1f710e82c5d18d45ec1f0579e2a7815cf1a92e105e9bdc641829e504a72d3f6", # Validated via Ed25519
        "metadata": {
            "software": "GHMC Disaster Emergency Broadcast Terminal v2.1",
            "device_model": "Emergency Server GHMC-HQ",
            "created_timestamp_mismatch": False,
            "gps_coordinates_present": True
        },
        "is_simulated": True,
        "intended_ground_truth": "AUTHENTIC"
    }
    genuine_file = samples_dir / "official_signed_advisory.json"
    with open(genuine_file, "w", encoding="utf-8") as f:
        json.dump(genuine_payload, f, indent=2)

    return {"viral_fake": fake_file, "official_genuine": genuine_file}

def generate_all_samples():
    """Generates all synthetic test datasets and scenario assets."""
    print("Generating synthetic citizen reports stream...")
    generate_citizen_reports_stream()
    print("Generating disaster NLP training corpus...")
    generate_disaster_nlp_corpus()
    print("Generating sample image frames...")
    generate_sample_images()
    print("Generating synthetic audio benchmarks...")
    generate_sample_audio()
    print("Generating benchmark scenario payloads...")
    generate_benchmark_scenario_payloads()
    print("All sample data generated successfully in:", settings.SAMPLES_DIR)

if __name__ == "__main__":
    generate_all_samples()
