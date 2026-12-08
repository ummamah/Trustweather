"""FastAPI main application entry point for TrustWeather AI."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from trustweather.api.routes_trust import router as trust_router
from trustweather.api.routes_intel import router as intel_router
from trustweather.api.routes_fusion import router as fusion_router
from trustweather.api.routes_reports import router as reports_router
from trustweather.config import settings

app = FastAPI(
    title="TrustWeather Public Information API",
    description=(
        "Traceable weather, natural-event reference, news, and authenticated citizen-report data. "
        "Source status and verification state are explicit; no automated model result is an official alert."
    ),
    version=settings.APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in settings.CORS_ALLOWED_ORIGINS.split(",")
        if origin.strip() and origin.strip() != "*"
    ],
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(trust_router)
app.include_router(intel_router)
app.include_router(fusion_router)
app.include_router(reports_router)


@app.get("/", tags=["Health"])
def root():
    return {
        "platform": "TrustWeather AI",
        "version": settings.APP_VERSION,
        "status": "available",
        "pipeline": "Fetch → Attribute → Label → Review",
        "target_city": settings.TARGET_CITY_NAME,
        "modules": {
            "trust_engine": "/trust",
            "intelligence_engine": "/intelligence",
            "fusion_firewall": "/fusion",
            "citizen_reports": "/reports",
        },
        "docs": "/docs",
    }


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "healthy", "target_city": settings.TARGET_CITY_NAME}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("trustweather.api.main:app", host="0.0.0.0", port=8000, reload=False)

