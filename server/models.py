"""Pydantic request and response schemas for the Central RMM Server."""

from typing import Optional

from pydantic import AliasChoices, BaseModel, Field


class HeartbeatRequest(BaseModel):
    """Telemetry payload sent periodically by an endpoint agent."""

    device_id: str = Field(
        ...,
        min_length=1,
        validation_alias=AliasChoices("device_id", "id"),
    )
    hostname: str = Field(..., min_length=1)
    os_info: str = Field(..., min_length=1)
    ip_address: str = Field(..., min_length=1)
    cpu_percent: float = Field(default=0.0, ge=0.0)
    ram_percent: float = Field(default=0.0, ge=0.0)
    disk_free_gb: float = Field(default=0.0, ge=0.0)


class CommandResponse(BaseModel):
    """Queued command record returned to an agent or dashboard."""

    id: int
    device_id: str
    command_key: str
    status: str
    created_at: str


class HeartbeatResponse(BaseModel):
    """Server acknowledgement to an agent heartbeat with optional pending command."""

    status: str
    device_id: str
    command: Optional[CommandResponse] = None


class CommandCreateRequest(BaseModel):
    """Payload sent by the dashboard to enqueue a whitelisted command."""

    device_id: str = Field(..., min_length=1)
    command_key: str = Field(..., min_length=1)


class CommandResultRequest(BaseModel):
    """Execution result reported by an endpoint agent."""

    output: str = ""
    is_error: bool = False
    exit_code: Optional[int] = None


class CommandResultResponse(BaseModel):
    """Confirmation after updating command status and writing an audit log."""

    status: str
    command_id: int
    command_status: str
    audit_log_id: int


class DeviceResponse(BaseModel):
    """Registered device status and latest telemetry."""

    id: str
    hostname: str
    os_info: str
    ip_address: str
    cpu_percent: float
    ram_percent: float
    disk_free_gb: float
    status: str
    last_seen: str


class AuditLogResponse(BaseModel):
    """Permanent execution log entry from the audit_logs table."""

    id: int
    command_id: Optional[int] = None
    device_id: str
    command_key: str
    output: str
    is_error: bool
    executed_at: str


class AnalyzeLogRequest(BaseModel):
    """Payload sent by the dashboard to request AI error analysis."""

    command_key: str = Field(..., min_length=1)
    error_output: str = Field(..., min_length=1)


class AnalyzeLogResponse(BaseModel):
    """AI-generated root cause and remediation guidance for an error log."""

    command_key: str
    model: str
    analysis: str
