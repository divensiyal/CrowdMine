import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, requests, schema, users, datasets
from app.api.uploads import router as upload_router
from app.api.validation import router as validation_router
from app.api.compatibility import router as compatibility_router
from app.api.quality import router as quality_router
from app.api.standardization import router as standardization_router
from app.api.duplicates import router as duplicate_router
from app.api.integration import router as integration_router
from app.api.contributions import router as contribution_router

from app.database.init_db import init_db


init_db()


app = FastAPI(
    title="CrowdMine API",
    description="CrowdMine collaborative data collection and dataset generation platform",
    version="0.2.0"
)


# The React dev server (Vite) runs on a different port than the API, so the
# browser needs CORS headers. Override with a comma-separated CORS_ORIGINS.
cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


# Existing CrowdMine modules
app.include_router(auth.router)
app.include_router(requests.router)
app.include_router(schema.router)
app.include_router(users.router)
app.include_router(datasets.router)

# Contribution and data processing modules
app.include_router(contribution_router)
app.include_router(upload_router)
app.include_router(validation_router)
app.include_router(compatibility_router)
app.include_router(quality_router)
app.include_router(standardization_router)
app.include_router(duplicate_router)
app.include_router(integration_router)


@app.get("/")
def home():
    return {
        "message": "CrowdMine backend is running!"
    }


@app.get("/health")
@app.get("/api/health")
def health_check():
    return {
        "status": "healthy"
    }
