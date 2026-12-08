import os

from dotenv import load_dotenv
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
from app.api.ai_validation import router as ai_validation_router
from app.api.public import router as public_router

from app.database.init_db import init_db


# Makes .env entries such as CORS_ORIGINS visible to os.getenv.
load_dotenv()

init_db()


app = FastAPI(
    title="CrowdMine API",
    description="CrowdMine collaborative data collection and dataset generation platform",
    version="0.1.0"
)


# Lets the React frontend (Vite dev server) call this API from the
# browser. Other addresses can be allowed with a comma-separated
# CORS_ORIGINS entry in .env.
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # Lets the frontend read a download's file name.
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

# AI-assisted validation framework
app.include_router(ai_validation_router)

# Public search, profiles and categories (no login needed)
app.include_router(public_router)


@app.get("/")
def home():
    return {
        "message": "CrowdMine backend is running!"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }