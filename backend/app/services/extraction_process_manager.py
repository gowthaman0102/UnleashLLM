"""Windows/POSIX extraction process supervisor."""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import time
from multiprocessing import Queue
from pathlib import Path
from uuid import UUID

from app.core.config import ROOT_DIR, settings
from app.services.worker_registry import (
    cleanup_run_dir,
    process_start_time,
    process_is_alive,
    registry_path,
    read_registry,
    write_registry,
    terminate_worker,
)

BACKEND_DIR = ROOT_DIR / "backend"


class STARTUPINFO(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("lpReserved", ctypes.c_wchar_p),
        ("lpDesktop", ctypes.c_wchar_p),
        ("lpTitle", ctypes.c_wchar_p),
        ("dwX", ctypes.c_ulong),
        ("dwY", ctypes.c_ulong),
        ("dwXSize", ctypes.c_ulong),
        ("dwYSize", ctypes.c_ulong),
        ("dwXCountChars", ctypes.c_ulong),
        ("dwYCountChars", ctypes.c_ulong),
        ("dwFillAttribute", ctypes.c_ulong),
        ("dwFlags", ctypes.c_ulong),
        ("wShowWindow", ctypes.c_ushort),
        ("cbReserved2", ctypes.c_ushort),
        ("lpReserved2", ctypes.POINTER(ctypes.c_ubyte)),
        ("hStdInput", ctypes.c_void_p),
        ("hStdOutput", ctypes.c_void_p),
        ("hStdError", ctypes.c_void_p),
    ]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("hProcess", ctypes.c_void_p),
        ("hThread", ctypes.c_void_p),
        ("dwProcessId", ctypes.c_ulong),
        ("dwThreadId", ctypes.c_ulong),
    ]


def _create_windows_suspended(command: list[str], cwd: Path) -> tuple[int, int, int]:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    startup = STARTUPINFO()
    startup.cb = ctypes.sizeof(STARTUPINFO)
    process_info = PROCESS_INFORMATION()
    command_line = subprocess.list2cmdline(command)
    if not kernel32.CreateProcessW(
        None,
        command_line,
        None,
        None,
        False,
        0x00000004,
        None,
        str(cwd),
        ctypes.byref(startup),
        ctypes.byref(process_info),
    ):
        raise OSError(ctypes.get_last_error(), "CreateProcessW failed")
    return process_info.hProcess, process_info.hThread, process_info.dwProcessId


def _assign_job(process_handle: int) -> int:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        raise OSError(ctypes.get_last_error(), "CreateJobObjectW failed")

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [
            (name, ctypes.c_ulonglong)
            for name in (
                "ReadOperationCount",
                "WriteOperationCount",
                "OtherOperationCount",
                "ReadTransferCount",
                "WriteTransferCount",
                "OtherTransferCount",
            )
        ]

    class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_longlong),
            ("PerJobUserTimeLimit", ctypes.c_longlong),
            ("LimitFlags", ctypes.c_ulong),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", ctypes.c_ulong),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", ctypes.c_ulong),
            ("SchedulingClass", ctypes.c_ulong),
        ]

    class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoInfo", IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
    info.BasicLimitInformation.LimitFlags = 0x00002000
    if not kernel32.SetInformationJobObject(job, 9, info, ctypes.sizeof(info)):
        kernel32.CloseHandle(job)
        raise OSError(ctypes.get_last_error(), "SetInformationJobObject failed")
    if not kernel32.AssignProcessToJobObject(job, process_handle):
        kernel32.CloseHandle(job)
        raise OSError(ctypes.get_last_error(), "AssignProcessToJobObject failed")
    return job


def _resume(thread_handle: int) -> None:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    if kernel32.ResumeThread(thread_handle) == 0xFFFFFFFF:
        raise OSError(ctypes.get_last_error(), "ResumeThread failed")


def _supervisor(
    request: dict,
    queue: Queue,
    run_id: UUID,
    worker_token: str,
) -> None:
    configured_temp_root = Path(request["extraction_temp_dir"])
    if not configured_temp_root.is_absolute():
        configured_temp_root = ROOT_DIR / configured_temp_root
    directory = configured_temp_root.resolve() / str(run_id) / worker_token
    directory.mkdir(parents=True, exist_ok=True)
    request_path = directory / "request.json"
    result_path = directory / "result.json"
    request_path.write_text(
        json.dumps(request, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    request["supervisor_pid"] = os.getpid()
    request["supervisor_start_time"] = process_start_time(os.getpid())
    if request["supervisor_start_time"] is None:
        queue.put(
            {
                "status": "error",
                "error_code": "SUPERVISOR_START_TIME",
                "error": "Unable to verify supervisor process start time.",
                "worker_token": worker_token,
            }
        )
        return
    request_path.write_text(
        json.dumps(request, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    worker = None
    job = None
    process_handle = None
    thread_handle = None
    try:
        command = [
            sys.executable,
            "-m",
            "app.services.extraction_worker",
            str(request_path),
            str(result_path),
            str(
                registry_path(
                    run_id,
                    worker_token,
                    configured_temp_root,
                )
            ),
        ]
        deadline = time.monotonic() + float(request["timeout_seconds"])
        if os.name == "nt":
            process_handle, thread_handle, pid = _create_windows_suspended(
                command, BACKEND_DIR
            )
            job = _assign_job(process_handle)
            start_time = process_start_time(pid)
            if start_time is None:
                raise RuntimeError("Unable to verify Windows worker start time.")
            write_registry(
                run_id,
                worker_token,
                pid,
                start_time,
                os.getpid(),
                request["supervisor_start_time"],
                int(request["parent_pid"]),
                Path(request["extraction_temp_dir"]),
            )
            _resume(thread_handle)
            while not result_path.exists():
                if time.monotonic() >= deadline:
                    raise TimeoutError("Extraction timeout exceeded.")
                time.sleep(0.01)
            queue.put(json.loads(result_path.read_text(encoding="utf-8")))
        else:
            worker = subprocess.Popen(
                command,
                cwd=BACKEND_DIR,
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            while not result_path.exists():
                if time.monotonic() >= deadline:
                    raise TimeoutError("Extraction timeout exceeded.")
                if worker.poll() is not None:
                    raise RuntimeError("Extraction worker exited without a result.")
                time.sleep(0.01)
            queue.put(json.loads(result_path.read_text(encoding="utf-8")))
    except Exception as exc:
        queue.put(
            {
                "status": "error",
                "error_code": type(exc).__name__,
                "error": str(exc)[:4000],
                "worker_token": worker_token,
            }
        )
    finally:
        if worker is not None:
            if worker.poll() is None:
                worker.terminate()
                try:
                    worker.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    worker.kill()
                    worker.wait(timeout=5)
        if job is not None:
            ctypes.WinDLL("kernel32", use_last_error=True).CloseHandle(job)
        if process_handle is not None:
            ctypes.WinDLL("kernel32", use_last_error=True).CloseHandle(process_handle)
        if thread_handle is not None:
            ctypes.WinDLL("kernel32", use_last_error=True).CloseHandle(thread_handle)
        cleanup_run_dir(
            run_id,
            worker_token,
            configured_temp_root,
        )


def run_extraction_process(
    run_id: UUID,
    worker_token: str,
    request: dict,
) -> dict:
    from multiprocessing import get_context

    context = get_context("spawn")
    queue = context.Queue()
    request["parent_pid"] = os.getpid()
    request["timeout_seconds"] = settings.extraction_timeout_seconds
    request["extraction_temp_dir"] = str(settings.extraction_temp_dir)
    supervisor = context.Process(
        target=_supervisor,
        args=(request, queue, run_id, worker_token),
        name=f"terratrace-extraction-supervisor-{run_id}",
    )
    supervisor.start()
    supervisor_start_time = process_start_time(supervisor.pid)
    if supervisor_start_time is None:
        supervisor.terminate()
        supervisor.join(timeout=5)
        raise RuntimeError("Unable to verify supervisor process start time.")
    try:
        result = queue.get(timeout=settings.extraction_timeout_seconds + 5)
        if result.get("status") == "error":
            raise RuntimeError(result.get("error", "Extraction supervisor failure"))
        return result
    except Exception as exc:
        registry = read_registry(run_id, worker_token)
        if supervisor.is_alive():
            supervisor.terminate()
        supervisor.join(timeout=5)
        if supervisor.is_alive():
            supervisor.kill()
            supervisor.join(timeout=5)
        if registry:
            pid = registry.get("pid")
            start_time = registry.get("process_start_time")
            if isinstance(pid, int) and isinstance(start_time, str):
                if process_is_alive(pid, start_time):
                    terminate_worker(pid, start_time)
                if process_is_alive(pid, start_time):
                    raise RuntimeError("Extraction worker did not terminate.")
        if process_is_alive(supervisor.pid, supervisor_start_time):
            raise RuntimeError("Extraction supervisor did not terminate.")
        raise RuntimeError("Extraction process timeout or supervisor failure.") from exc
    finally:
        if supervisor.is_alive():
            supervisor.terminate()
            supervisor.join(timeout=5)
        queue.close()
        queue.join_thread()
