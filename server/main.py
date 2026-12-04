"""Minimal FastAPI entry point for the Central RMM Server (Stage 1)."""

from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException

try:
    from server.database import DB_PATH, get_connection, init_db
except ImportError:
    from database import DB_PATH, get_connection, init_db

load_dotenv()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize the SQLite database automatically when the server starts."""
    init_db()
    yield


app = FastAPI(
    title="Mini RMM Console Server",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/api/health")
def health_check():
    """Return server health status and verify SQLite database connectivity."""
    try:
        with get_connection(DB_PATH) as conn:
            conn.execute("SELECT 1;").fetchone()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}") from exc

    return {
        "status": "ok",
        "service": "Mini RMM Console Server",
        "database": "connected",
    }
