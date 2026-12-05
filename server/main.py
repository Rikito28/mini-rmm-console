"""FastAPI entry point and REST API endpoints for the Central RMM Server."""

import os
import secrets
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Security, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import APIKeyHeader
from fastapi.staticfiles import StaticFiles
from google import genai

try:
    from server.database import DB_PATH, get_connection, init_db
    from server.models import (
        AnalyzeLogRequest,
        AnalyzeLogResponse,
        AuditLogResponse,
        CommandCreateRequest,
        CommandResponse,
        CommandResultRequest,
        CommandResultResponse,
        DeviceResponse,
        HeartbeatRequest,
        HeartbeatResponse,
    )
except ImportError:
    from database import DB_PATH, get_connection, init_db
    from models import (
        AnalyzeLogRequest,
        AnalyzeLogResponse,
        AuditLogResponse,
        CommandCreateRequest,
        CommandResponse,
        CommandResultRequest,
        CommandResultResponse,
        DeviceResponse,
        HeartbeatRequest,
        HeartbeatResponse,
    )

load_dotenv()

OFFLINE_TIMEOUT_SECONDS = 30
GEMINI_MODEL_NAME = "gemini-3.5-flash-lite"
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def _utc_now() -> datetime:
    """Return the current UTC datetime."""
    return datetime.now(timezone.utc)


def _utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return _utc_now().isoformat()


def _parse_timestamp(value: str) -> datetime:
    """Parse an ISO-8601 or SQLite DATETIME string into a timezone-aware UTC datetime."""
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        parsed = datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


@contextmanager
def db_session():
    """Provide a managed SQLite connection with automatic commit/rollback and closing."""
    conn = get_connection(DB_PATH)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def verify_api_key(api_key: Optional[str] = Security(api_key_header)) -> str:
    """Validate the X-API-Key header against RMM_API_KEY from environment variables."""
    expected_key = os.getenv("RMM_API_KEY", "").strip()
    if not expected_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="RMM_API_KEY is not configured on the server.",
        )
    if not api_key or not secrets.compare_digest(api_key, expected_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key header.",
        )
    return api_key


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize the SQLite database automatically when the server starts."""
    init_db()
    yield


app = FastAPI(
    title="Mini RMM Console Server",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health_check():
    """Return server health status and verify SQLite database connectivity."""
    try:
        with db_session() as conn:
            conn.execute("SELECT 1;").fetchone()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database unavailable: {exc}",
        ) from exc

    return {
        "status": "ok",
        "service": "Mini RMM Console Server",
        "database": "connected",
    }


@app.post("/api/heartbeat", response_model=HeartbeatResponse)
def receive_heartbeat(
    payload: HeartbeatRequest,
    _api_key: str = Depends(verify_api_key),
):
    """Register or update device telemetry and dispatch the oldest pending command."""
    now_iso = _utc_now_iso()
    dispatched_command: Optional[CommandResponse] = None

    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE;")
        conn.execute(
            """
            INSERT INTO devices (
                id, hostname, os_info, ip_address,
                cpu_percent, ram_percent, disk_free_gb, status, last_seen
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'Online', ?)
            ON CONFLICT(id) DO UPDATE SET
                hostname = excluded.hostname,
                os_info = excluded.os_info,
                ip_address = excluded.ip_address,
                cpu_percent = excluded.cpu_percent,
                ram_percent = excluded.ram_percent,
                disk_free_gb = excluded.disk_free_gb,
                status = 'Online',
                last_seen = excluded.last_seen;
            """,
            (
                payload.device_id,
                payload.hostname,
                payload.os_info,
                payload.ip_address,
                payload.cpu_percent,
                payload.ram_percent,
                payload.disk_free_gb,
                now_iso,
            ),
        )

        row = conn.execute(
            """
            SELECT id, device_id, command_key, status, created_at
            FROM commands
            WHERE device_id = ? AND LOWER(status) = 'pending'
            ORDER BY created_at ASC, id ASC
            LIMIT 1;
            """,
            (payload.device_id,),
        ).fetchone()

        if row is not None:
            conn.execute(
                "UPDATE commands SET status = 'sent' WHERE id = ?;",
                (row["id"],),
            )
            dispatched_command = CommandResponse(
                id=row["id"],
                device_id=row["device_id"],
                command_key=row["command_key"],
                status="sent",
                created_at=row["created_at"],
            )

    return HeartbeatResponse(
        status="ok",
        device_id=payload.device_id,
        command=dispatched_command,
    )


@app.post(
    "/api/commands",
    response_model=CommandResponse,
    status_code=status.HTTP_201_CREATED,
)
def enqueue_command(
    payload: CommandCreateRequest,
    _api_key: str = Depends(verify_api_key),
):
    """Queue a new command for a registered target device."""
    command_key = payload.command_key.strip()
    if not command_key:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="command_key cannot be empty.",
        )

    now_iso = _utc_now_iso()

    with db_session() as conn:
        device = conn.execute(
            "SELECT id FROM devices WHERE id = ?;",
            (payload.device_id,),
        ).fetchone()
        if device is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Device '{payload.device_id}' not found.",
            )

        cursor = conn.execute(
            """
            INSERT INTO commands (device_id, command_key, status, created_at)
            VALUES (?, ?, 'pending', ?);
            """,
            (payload.device_id, command_key, now_iso),
        )
        command_id = cursor.lastrowid

    return CommandResponse(
        id=command_id,
        device_id=payload.device_id,
        command_key=command_key,
        status="pending",
        created_at=now_iso,
    )


@app.post("/api/commands/{command_id}/result", response_model=CommandResultResponse)
def report_command_result(
    command_id: int,
    payload: CommandResultRequest,
    _api_key: str = Depends(verify_api_key),
):
    """Record command execution result from an agent and write a permanent audit log."""
    is_error = payload.is_error or (
        payload.exit_code is not None and payload.exit_code != 0
    )
    command_status = "failed" if is_error else "completed"
    executed_at = _utc_now_iso()

    with db_session() as conn:
        command = conn.execute(
            "SELECT id, device_id, command_key FROM commands WHERE id = ?;",
            (command_id,),
        ).fetchone()
        if command is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Command '{command_id}' not found.",
            )

        conn.execute(
            "UPDATE commands SET status = ? WHERE id = ?;",
            (command_status, command_id),
        )

        cursor = conn.execute(
            """
            INSERT INTO audit_logs (
                command_id, device_id, command_key, output, is_error, executed_at
            )
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (
                command_id,
                command["device_id"],
                command["command_key"],
                payload.output,
                1 if is_error else 0,
                executed_at,
            ),
        )
        audit_log_id = cursor.lastrowid

    return CommandResultResponse(
        status="ok",
        command_id=command_id,
        command_status=command_status,
        audit_log_id=audit_log_id,
    )


@app.get("/api/devices", response_model=list[DeviceResponse])
def list_devices(_api_key: str = Depends(verify_api_key)):
    """Return all devices and automatically mark stale devices (>30s) as Offline."""
    now = _utc_now()
    devices: list[DeviceResponse] = []

    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT id, hostname, os_info, ip_address,
                   cpu_percent, ram_percent, disk_free_gb, status, last_seen
            FROM devices
            ORDER BY last_seen DESC, hostname ASC;
            """
        ).fetchall()

        stale_ids: list[str] = []
        for row in rows:
            device_status = row["status"]
            last_seen_dt = _parse_timestamp(row["last_seen"])
            if (now - last_seen_dt).total_seconds() > OFFLINE_TIMEOUT_SECONDS:
                if device_status != "Offline":
                    stale_ids.append(row["id"])
                device_status = "Offline"

            devices.append(
                DeviceResponse(
                    id=row["id"],
                    hostname=row["hostname"],
                    os_info=row["os_info"],
                    ip_address=row["ip_address"],
                    cpu_percent=row["cpu_percent"],
                    ram_percent=row["ram_percent"],
                    disk_free_gb=row["disk_free_gb"],
                    status=device_status,
                    last_seen=row["last_seen"],
                )
            )

        if stale_ids:
            placeholders = ",".join("?" for _ in stale_ids)
            conn.execute(
                f"UPDATE devices SET status = 'Offline' WHERE id IN ({placeholders});",
                stale_ids,
            )

    return devices


@app.get("/api/logs", response_model=list[AuditLogResponse])
def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=500),
    device_id: Optional[str] = Query(default=None),
    _api_key: str = Depends(verify_api_key),
):
    """Return the latest command execution history from audit_logs."""
    with db_session() as conn:
        if device_id:
            rows = conn.execute(
                """
                SELECT id, command_id, device_id, command_key, output, is_error, executed_at
                FROM audit_logs
                WHERE device_id = ?
                ORDER BY executed_at DESC, id DESC
                LIMIT ?;
                """,
                (device_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, command_id, device_id, command_key, output, is_error, executed_at
                FROM audit_logs
                ORDER BY executed_at DESC, id DESC
                LIMIT ?;
                """,
                (limit,),
            ).fetchall()

    return [
        AuditLogResponse(
            id=row["id"],
            command_id=row["command_id"],
            device_id=row["device_id"],
            command_key=row["command_key"],
            output=row["output"] or "",
            is_error=bool(row["is_error"]),
            executed_at=row["executed_at"],
        )
        for row in rows
    ]


@app.post("/api/analyze-log", response_model=AnalyzeLogResponse)
def analyze_error_log(
    payload: AnalyzeLogRequest,
    _api_key: str = Depends(verify_api_key),
):
    """Analyze a failed command log using Google Gemini API (gemini-3.5-flash-lite)."""
    command_key = payload.command_key.strip()
    error_output = payload.error_output.strip()
    if not command_key or not error_output:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="command_key and error_output cannot be empty.",
        )

    gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not gemini_api_key or gemini_api_key == "your-google-gemini-api-key-here":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GEMINI_API_KEY is not configured on the server.",
        )

    prompt = (
        "Anda adalah asisten Senior IT Support / System Administrator.\n"
        "Analisis kegagalan eksekusi perintah RMM berikut dan berikan jawaban "
        "dalam bahasa Indonesia yang ringkas, jelas, dan langsung dapat ditindaklanjuti.\n\n"
        f"Command Key: {command_key}\n"
        f"Output / Pesan Galat:\n{error_output}\n\n"
        "Format jawaban:\n"
        "1. Akar Penyebab Galat: (jelaskan penyebab utama secara singkat)\n"
        "2. Langkah Perbaikan Praktis: (poin-poin langkah konkret bagi staf IT Support)"
    )

    try:
        client = genai.Client(api_key=gemini_api_key)
        response = client.models.generate_content(
            model=GEMINI_MODEL_NAME,
            contents=prompt,
        )
        analysis_text = (response.text or "").strip()
        if not analysis_text:
            raise ValueError("Empty response returned by Gemini API.")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to analyze log with Gemini API: {exc}",
        ) from exc

    return AnalyzeLogResponse(
        command_key=command_key,
        model=GEMINI_MODEL_NAME,
        analysis=analysis_text,
    )


DASHBOARD_DIR = Path(__file__).resolve().parent.parent / "dashboard"
if DASHBOARD_DIR.is_dir():
    app.mount(
        "/",
        StaticFiles(directory=str(DASHBOARD_DIR), html=True),
        name="dashboard",
    )
