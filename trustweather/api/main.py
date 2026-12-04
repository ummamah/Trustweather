"""FastAPI main application entry point for TrustWeather AI."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from trustweather.api.routes_trust import router as trust_router
from trustweather.api.routes_intel import router as intel_router
from trustweather.api.routes_fusion import router as fusion_router

app = FastAPI(
    title="TrustWeather AI API",
    description=(
        "AI-Powered National Disaster Intelligence & Emergency Communication Security Platform.\n\n"
        "**Core Pipeline:** Sense → Verify → Correlate → Trust → Respond\n\n"
        "Modules: Emergency Trust Engine | Disaster Intelligence Engine | Intelligence Fusion Layer\n\n"
        "> ⚠️ Authority credentials are SIMULATED for research and demonstration purposes."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(trust_router)
app.include_router(intel_router)
app.include_router(fusion_router)


@app.get("/", tags=["Health"])
def root():
    return {
        "platform": "TrustWeather AI",
        "version": "1.0.0",
        "status": "operational",
        "pipeline": "Sense → Verify → Correlate → Trust → Respond",
        "target_city": "Hyderabad, India (17.385, 78.4867)",
        "modules": {
            "trust_engine": "/trust",
            "intelligence_engine": "/intelligence",
            "fusion_firewall": "/fusion",
        },
        "docs": "/docs",
    }


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("trustweather.api.main:app", host="0.0.0.0", port=8000, reload=False)

