"""Worker registry and process verification."""

from __future__ import annotations

import json
import os
import signal
import shutil
import time
from pathlib import Path
from uuid import UUID

from app.core.config import ROOT_DIR, settings

_KERNEL32_NT = None


def _get_kernel32():
    """Return Windows kernel32 DLL with explicit 64-bit-safe wintypes signatures."""
    global _KERNEL32_NT
    if _KERNEL32_NT is None:
        import ctypes
        from ctypes import wintypes

        dll = ctypes.WinDLL("kernel32", use_last_error=True)
        dll.OpenProcess.argtypes = [
            wintypes.DWORD,
            wintypes.BOOL,
            wintypes.DWORD,
        ]
        dll.OpenProcess.restype = wintypes.HANDLE
        dll.GetProcessTimes.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(wintypes.FILETIME),
            ctypes.POINTER(wintypes.FILETIME),
            ctypes.POINTER(wintypes.FILETIME),
            ctypes.POINTER(wintypes.FILETIME),
        ]
        dll.GetProcessTimes.restype = wintypes.BOOL
        dll.GetExitCodeProcess.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(wintypes.DWORD),
        ]
        dll.GetExitCodeProcess.restype = wintypes.BOOL
        dll.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        dll.TerminateProcess.restype = wintypes.BOOL
        dll.CloseHandle.argtypes = [wintypes.HANDLE]
        dll.CloseHandle.restype = wintypes.BOOL
        _KERNEL32_NT = dll
    return _KERNEL32_NT


def root_dir(configured_root: Path | str | None = None) -> Path:
    configured = Path(
        configured_root if configured_root is not None else settings.extraction_temp_dir
    )
    if not configured.is_absolute():
        configured = ROOT_DIR / configured
    return configured.resolve()


def run_dir(
    run_id: UUID,
    worker_token: str,
    configured_root: Path | None = None,
) -> Path:
    return root_dir(configured_root) / str(run_id) / worker_token


def registry_path(
    run_id: UUID,
    worker_token: str,
    configured_root: Path | None = None,
) -> Path:
    return run_dir(run_id, worker_token, configured_root) / "worker.json"


def write_registry(
    run_id: UUID,
    worker_token: str,
    pid: int,
    process_start_time: str,
    supervisor_pid: int,
    supervisor_start_time: str,
    parent_pid: int,
    configured_root: Path | None = None,
) -> Path:
    path = registry_path(run_id, worker_token, configured_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "run_id": str(run_id),
        "worker_token": worker_token,
        "pid": pid,
        "process_start_time": process_start_time,
        "supervisor_pid": supervisor_pid,
        "supervisor_start_time": supervisor_start_time,
        "parent_pid": parent_pid,
        "started_at": time.time(),
    }
    temporary = path.with_suffix(".json.part")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    os.replace(temporary, path)
    return path


def read_registry(run_id: UUID, worker_token: str) -> dict | None:
    path = registry_path(run_id, worker_token)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if payload.get("run_id") != str(run_id):
        return None
    if payload.get("worker_token") != worker_token:
        return None
    return payload


def process_start_time(pid: int) -> str | None:
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            kernel32 = _get_kernel32()
            process = kernel32.OpenProcess(0x1000, False, pid)
            if not process:
                return None
            try:
                creation = wintypes.FILETIME()
                exit_time = wintypes.FILETIME()
                kernel_time = wintypes.FILETIME()
                user_time = wintypes.FILETIME()
                result = kernel32.GetProcessTimes(
                    process,
                    ctypes.byref(creation),
                    ctypes.byref(exit_time),
                    ctypes.byref(kernel_time),
                    ctypes.byref(user_time),
                )
                if not result:
                    return None
                return f"{creation.dwHighDateTime}:{creation.dwLowDateTime}"
            finally:
                kernel32.CloseHandle(process)
        except (OSError, AttributeError):
            return None
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        return stat.rsplit(")", 1)[1].split()[19]
    except (OSError, IndexError):
        return None


def process_is_alive(pid: int, expected_start_time: str) -> bool:
    current = process_start_time(pid)
    if current is None or current != expected_start_time:
        return False
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            kernel32 = _get_kernel32()
            process = kernel32.OpenProcess(0x1000, False, pid)
            if not process:
                return False
            try:
                exit_code = wintypes.DWORD()
                result = kernel32.GetExitCodeProcess(process, ctypes.byref(exit_code))
                return bool(result) and exit_code.value == 259
            finally:
                kernel32.CloseHandle(process)
        except (OSError, AttributeError):
            return False
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ProcessLookupError):
        return False


def terminate_worker(pid: int, process_start_time: str) -> None:
    if not process_is_alive(pid, process_start_time):
        return
    if os.name == "nt":
        try:
            kernel32 = _get_kernel32()
            process = kernel32.OpenProcess(0x0001, False, pid)
            if process:
                try:
                    kernel32.TerminateProcess(process, 1)
                finally:
                    kernel32.CloseHandle(process)
        except OSError:
            return
    else:
        try:
            os.killpg(pid, signal.SIGTERM)
        except (OSError, ProcessLookupError):
            return


def cleanup_run_dir(
    run_id: UUID,
    worker_token: str,
    configured_root: Path | None = None,
) -> None:
    path = run_dir(run_id, worker_token, configured_root)
    try:
        shutil.rmtree(path, ignore_errors=True)
        parent = path.parent
        try:
            parent.rmdir()
        except OSError:
            pass
    except OSError:
        return


def startup_cleanup() -> None:
    root = root_dir()
    if not root.exists():
        return
    for run_dir_path in root.iterdir():
        if not run_dir_path.is_dir():
            continue
        for token_dir in run_dir_path.iterdir():
            if not token_dir.is_dir():
                continue
            registry = token_dir / "worker.json"
            try:
                payload = json.loads(registry.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            pid = payload.get("pid")
            start_time = payload.get("process_start_time")
            if not isinstance(pid, int) or not isinstance(start_time, str):
                continue
            if process_is_alive(pid, start_time):
                continue
            supervisor_pid = payload.get("supervisor_pid")
            supervisor_start_time = payload.get("supervisor_start_time")
            if (
                isinstance(supervisor_pid, int)
                and isinstance(supervisor_start_time, str)
                and process_is_alive(supervisor_pid, supervisor_start_time)
            ):
                continue
            try:
                for child in token_dir.rglob("*"):
                    if child.is_file():
                        child.unlink(missing_ok=True)
                token_dir.rmdir()
            except OSError:
                continue


def shutdown_all() -> None:
    root = root_dir()
    if not root.exists():
        return
    current_pid = os.getpid()
    multi_worker = settings.uvicorn_workers > 1
    for run_dir_path in root.iterdir():
        if not run_dir_path.is_dir():
            continue
        for token_dir in run_dir_path.iterdir():
            if not token_dir.is_dir():
                continue
            registry = token_dir / "worker.json"
            try:
                payload = json.loads(registry.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if multi_worker and payload.get("parent_pid") != current_pid:
                continue
            pid = payload.get("pid")
            start_time = payload.get("process_start_time")
            supervisor_pid = payload.get("supervisor_pid")
            supervisor_start_time = payload.get("supervisor_start_time")
            if isinstance(pid, int) and isinstance(start_time, str):
                terminate_worker(pid, start_time)
            if (
                isinstance(supervisor_pid, int)
                and isinstance(supervisor_start_time, str)
                and process_is_alive(supervisor_pid, supervisor_start_time)
            ):
                try:
                    os.kill(supervisor_pid, signal.SIGTERM)
                except OSError:
                    pass
