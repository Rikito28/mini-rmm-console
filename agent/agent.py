"""Cross-platform Endpoint Agent for the Mini RMM Console (Windows & Linux)."""

import hashlib
import ipaddress
import logging
import os
import platform
import socket
import subprocess
import time
import uuid
from pathlib import Path
from typing import Optional

import psutil
import requests
from dotenv import load_dotenv

# Load .env from current working directory or project root if present
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env")
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("rmm-agent")

HEARTBEAT_INTERVAL_SECONDS = int(os.getenv("RMM_HEARTBEAT_INTERVAL", "10"))
COMMAND_TIMEOUT_SECONDS = int(os.getenv("RMM_COMMAND_TIMEOUT", "30"))
REQUEST_TIMEOUT_SECONDS = int(os.getenv("RMM_REQUEST_TIMEOUT", "10"))

# Strict Command Allowlist: maps normalized command_key -> OS-specific argv list (shell=False)
COMMAND_ALLOWLIST: dict[str, dict[str, list[str]]] = {
    "flush_dns": {
        "windows": ["ipconfig", "/flushdns"],
        "linux": ["resolvectl", "flush-caches"],
    },
    "restart_spooler": {
        "windows": [
            "powershell",
            "-NoProfile",
            "-Command",
            "Restart-Service -Name Spooler -Force",
        ],
        "linux": ["systemctl", "restart", "cups"],
    },
    "ping_gateway": {
        "windows": ["ping", "-n", "4", "{gateway}"],
        "linux": ["ping", "-c", "4", "{gateway}"],
    },
    "check_top_processes": {
        "windows": [
            "powershell",
            "-NoProfile",
            "-Command",
            "Get-Process | Sort-Object WorkingSet64 -Descending | "
            "Select-Object -First 5 Name, Id, "
            "@{Name='MemoryMB';Expression={[math]::Round($_.WorkingSet64/1MB,2)}} | "
            "Format-Table -AutoSize",
        ],
        "linux": ["ps", "-eo", "pid,comm,%mem,rss", "--sort=-%mem"],
    },
}

_LINUX_FALLBACKS: dict[str, list[str]] = {
    "flush_dns": ["systemd-resolve", "--flush-caches"],
    "restart_spooler": ["service", "cups", "restart"],
}


def get_server_config() -> tuple[str, str]:
    """Read RMM server URL and API key from environment variables."""
    server_url = (
        os.getenv("RMM_SERVER_URL")
        or os.getenv("SERVER_URL")
        or "http://127.0.0.1:8000"
    ).strip().rstrip("/")
    api_key = os.getenv("RMM_API_KEY", "").strip()
    return server_url, api_key


def get_device_id(hostname: str) -> str:
    """Return an explicit RMM_DEVICE_ID or derive a deterministic per-device ID."""
    override = os.getenv("RMM_DEVICE_ID", "").strip()
    if override:
        return override
    fingerprint = f"{hostname}-{uuid.getnode()}".encode("utf-8")
    short_hash = hashlib.sha256(fingerprint).hexdigest()[:8]
    return f"{hostname}-{short_hash}"


def get_local_ip() -> str:
    """Determine the primary local outbound IPv4 address without sending network traffic."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"
    finally:
        sock.close()


def get_default_gateway() -> str:
    """Detect the default gateway IPv4 address for the current OS, falling back to 8.8.8.8."""
    os_name = platform.system().lower()
    candidate: Optional[str] = None

    try:
        if os_name == "linux":
            route_file = Path("/proc/net/route")
            if route_file.exists():
                for line in route_file.read_text(encoding="utf-8").splitlines()[1:]:
                    fields = line.strip().split()
                    if len(fields) >= 3 and fields[1] == "00000000":
                        gw_hex = fields[2]
                        if len(gw_hex) == 8:
                            gw_bytes = bytes.fromhex(gw_hex)
                            candidate = socket.inet_ntoa(gw_bytes[::-1])
                            break
        elif os_name == "windows":
            result = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "(Get-NetRoute -DestinationPrefix '0.0.0.0/0' | "
                    "Sort-Object RouteMetric | Select-Object -First 1).NextHop",
                ],
                capture_output=True,
                text=True,
                timeout=5,
                shell=False,
            )
            if result.returncode == 0:
                candidate = result.stdout.strip().splitlines()[0].strip() if result.stdout.strip() else None
    except (OSError, subprocess.SubprocessError, ValueError):
        candidate = None

    if candidate:
        try:
            ip_obj = ipaddress.ip_address(candidate)
            if not ip_obj.is_unspecified:
                return str(ip_obj)
        except ValueError:
            pass

    return "8.8.8.8"


def collect_telemetry() -> dict:
    """Collect host identity and system resource metrics using psutil."""
    hostname = socket.gethostname() or platform.node() or "unknown-host"
    device_id = get_device_id(hostname)
    os_info = f"{platform.system()} {platform.release()} ({platform.machine()})"
    ip_address = get_local_ip()

    cpu_percent = round(psutil.cpu_percent(interval=1.0), 1)
    ram_percent = round(psutil.virtual_memory().percent, 1)

    disk_root = os.path.abspath(os.sep)
    disk_free_gb = round(psutil.disk_usage(disk_root).free / (1024 ** 3), 2)

    return {
        "device_id": device_id,
        "hostname": hostname,
        "os_info": os_info,
        "ip_address": ip_address,
        "cpu_percent": cpu_percent,
        "ram_percent": ram_percent,
        "disk_free_gb": disk_free_gb,
    }


def _format_process_output(stdout: str, stderr: str) -> str:
    """Combine stdout and stderr into a single readable string."""
    parts = []
    if stdout and stdout.strip():
        parts.append(stdout.strip())
    if stderr and stderr.strip():
        parts.append(stderr.strip())
    return "\n".join(parts)


def execute_whitelisted_command(command_key: str) -> tuple[str, bool, int]:
    """Validate command_key against COMMAND_ALLOWLIST and execute safely if permitted."""
    normalized_key = command_key.strip().lower()
    if normalized_key not in COMMAND_ALLOWLIST:
        msg = (
            f"SECURITY REJECTION: Command '{command_key}' is not in the "
            "agent allowlist and was blocked."
        )
        logger.warning(msg)
        return msg, True, 1

    os_name = platform.system().lower()
    if os_name not in ("windows", "linux"):
        msg = f"Unsupported operating system '{platform.system()}' for command '{normalized_key}'."
        logger.error(msg)
        return msg, True, 1

    cmd_template = COMMAND_ALLOWLIST[normalized_key][os_name]
    if normalized_key == "ping_gateway":
        gateway = get_default_gateway()
        cmd_args = [arg.replace("{gateway}", gateway) for arg in cmd_template]
    else:
        cmd_args = list(cmd_template)

    logger.info("Executing allowed command '%s': %s", normalized_key, cmd_args)

    try:
        result = subprocess.run(
            cmd_args,
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT_SECONDS,
            shell=False,
        )
    except FileNotFoundError as exc:
        if os_name == "linux" and normalized_key in _LINUX_FALLBACKS:
            fallback_args = _LINUX_FALLBACKS[normalized_key]
            logger.info("Primary binary missing, trying fallback: %s", fallback_args)
            try:
                result = subprocess.run(
                    fallback_args,
                    capture_output=True,
                    text=True,
                    timeout=COMMAND_TIMEOUT_SECONDS,
                    shell=False,
                )
            except (FileNotFoundError, OSError, subprocess.TimeoutExpired) as fb_exc:
                return f"Command binary not found or failed: {fb_exc}", True, 1
        else:
            return f"Command binary not found: {exc}", True, 1
    except subprocess.TimeoutExpired:
        return (
            f"Command '{normalized_key}' timed out after {COMMAND_TIMEOUT_SECONDS}s.",
            True,
            124,
        )
    except OSError as exc:
        return f"OS error while executing '{normalized_key}': {exc}", True, 1

    stdout = result.stdout or ""
    stderr = result.stderr or ""

    if normalized_key == "check_top_processes" and os_name == "linux" and stdout:
        lines = stdout.splitlines()
        stdout = "\n".join(lines[:6])

    output = _format_process_output(stdout, stderr)
    if not output:
        output = f"Command '{normalized_key}' finished with exit code {result.returncode}."

    is_error = result.returncode != 0
    return output, is_error, result.returncode


def send_heartbeat(
    session: requests.Session,
    server_url: str,
    telemetry: dict,
) -> Optional[dict]:
    """Send telemetry to POST /api/heartbeat and return any dispatched command."""
    response = session.post(
        f"{server_url}/api/heartbeat",
        json=telemetry,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    data = response.json()
    return data.get("command")


def send_command_result(
    session: requests.Session,
    server_url: str,
    command_id: int,
    output: str,
    is_error: bool,
    exit_code: int,
) -> None:
    """Report command execution result back to POST /api/commands/{command_id}/result."""
    response = session.post(
        f"{server_url}/api/commands/{command_id}/result",
        json={
            "output": output,
            "is_error": is_error,
            "exit_code": exit_code,
        },
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()


def run_agent_cycle(session: requests.Session, server_url: str) -> None:
    """Run one heartbeat + optional command execution cycle with network resilience."""
    telemetry = collect_telemetry()

    try:
        command = send_heartbeat(session, server_url, telemetry)
    except requests.RequestException as exc:
        logger.warning("Failed to reach RMM server at %s: %s", server_url, exc)
        return
    except ValueError as exc:
        logger.warning("Invalid JSON response from server: %s", exc)
        return

    logger.info(
        "Heartbeat sent (%s | CPU: %.1f%% | RAM: %.1f%% | Disk Free: %.2f GB)",
        telemetry["device_id"],
        telemetry["cpu_percent"],
        telemetry["ram_percent"],
        telemetry["disk_free_gb"],
    )

    if not command:
        return

    command_id = command.get("id")
    command_key = command.get("command_key", "")
    if command_id is None:
        logger.warning("Received malformed command payload without 'id': %s", command)
        return

    output, is_error, exit_code = execute_whitelisted_command(command_key)

    try:
        send_command_result(session, server_url, command_id, output, is_error, exit_code)
        logger.info(
            "Reported result for command #%s (%s) -> is_error=%s",
            command_id,
            command_key,
            is_error,
        )
    except requests.RequestException as exc:
        logger.warning(
            "Failed to report result for command #%s to %s: %s",
            command_id,
            server_url,
            exc,
        )


def main() -> None:
    """Start the continuous 10-second heartbeat and command polling loop."""
    server_url, api_key = get_server_config()
    if not api_key:
        logger.error("RMM_API_KEY is not set in .env or environment variables.")
        raise SystemExit(1)

    session = requests.Session()
    session.headers.update({"X-API-Key": api_key})

    logger.info(
        "Starting Mini RMM Agent (OS=%s, Server=%s, Interval=%ss)",
        platform.system(),
        server_url,
        HEARTBEAT_INTERVAL_SECONDS,
    )

    try:
        while True:
            cycle_start = time.monotonic()
            run_agent_cycle(session, server_url)
            elapsed = time.monotonic() - cycle_start
            sleep_seconds = max(0.0, HEARTBEAT_INTERVAL_SECONDS - elapsed)
            time.sleep(sleep_seconds)
    except KeyboardInterrupt:
        logger.info("Mini RMM Agent stopped by user.")
    finally:
        session.close()


if __name__ == "__main__":
    main()
