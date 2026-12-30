"""Windows/POSIX extraction process supervisor with granular error taxonomy."""

from __future__ import annotations

import ctypes
import json
import logging
import os
import queue as queue_module
import subprocess
import sys
import time
from multiprocessing import Queue
from pathlib import Path
from uuid import UUID

from app.core.config import ROOT_DIR, settings
from app.services.worker_registry import (
    cleanup_run_dir,
    process_is_alive,
    process_start_time,
    read_registry,
    registry_path,
    terminate_worker,
    write_registry,
)

BACKEND_DIR = ROOT_DIR / "backend"
logger = logging.getLogger(__name__)
_KERNEL32_NT = None


class ExtractionProcessError(RuntimeError):
    """Base error preserving structured process supervision failure metadata."""

    def __init__(
        self,
        message: str,
        *,
        failure_category: str,
        error_code: str,
        public_message: str,
        supervisor_pid: int | None = None,
        worker_pid: int | None = None,
        worker_error_code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.failure_category = failure_category
        self.error_code = error_code
        self.public_message = public_message
        self.supervisor_pid = supervisor_pid
        self.worker_pid = worker_pid
        self.worker_error_code = worker_error_code


class ExtractionTimeoutError(ExtractionProcessError):
    """Raised when extraction genuinely exceeds the configured execution timeout."""

    def __init__(
        self,
        message: str = "Extraction process timeout exceeded.",
        *,
        supervisor_pid: int | None = None,
        worker_pid: int | None = None,
    ) -> None:
        super().__init__(
            message,
            failure_category="timeout",
            error_code="EXTRACTION_TIMEOUT",
            public_message="Extraction timed out.",
            supervisor_pid=supervisor_pid,
            worker_pid=worker_pid,
        )


class SupervisorStartupError(ExtractionProcessError):
    """Raised when the supervisor process fails to start or exits before reporting."""

    def __init__(
        self,
        message: str,
        *,
        supervisor_pid: int | None = None,
    ) -> None:
        super().__init__(
            message,
            failure_category="supervisor_startup",
            error_code="SUPERVISOR_STARTUP_FAILED",
            public_message="Document extraction supervisor failed to start.",
            supervisor_pid=supervisor_pid,
        )


class WorkerStartupError(ExtractionProcessError):
    """Raised when the isolated worker process fails to launch or exits without a result."""

    def __init__(
        self,
        message: str,
        *,
        supervisor_pid: int | None = None,
        worker_pid: int | None = None,
    ) -> None:
        super().__init__(
            message,
            failure_category="worker_startup",
            error_code="WORKER_STARTUP_FAILED",
            public_message="Document extraction worker failed to start.",
            supervisor_pid=supervisor_pid,
            worker_pid=worker_pid,
        )


class WorkerExecutionError(ExtractionProcessError):
    """Raised when the worker executes and reports a document extraction/validation error."""

    def __init__(
        self,
        message: str,
        *,
        supervisor_pid: int | None = None,
        worker_pid: int | None = None,
        worker_error_code: str | None = None,
    ) -> None:
        super().__init__(
            message,
            failure_category="worker_execution",
            error_code="EXTRACTION_FAILED",
            public_message="Extraction failed.",
            supervisor_pid=supervisor_pid,
            worker_pid=worker_pid,
            worker_error_code=worker_error_code,
        )


class WorkerResultError(ExtractionProcessError):
    """Raised when the worker result payload is unreadable or malformed."""

    def __init__(
        self,
        message: str,
        *,
        supervisor_pid: int | None = None,
        worker_pid: int | None = None,
    ) -> None:
        super().__init__(
            message,
            failure_category="worker_result",
            error_code="WORKER_RESULT_INVALID",
            public_message="Document extraction worker produced an invalid result.",
            supervisor_pid=supervisor_pid,
            worker_pid=worker_pid,
        )


class ExtractionIPCError(ExtractionProcessError):
    """Raised when supervisor-to-parent IPC fails unexpectedly."""

    def __init__(
        self,
        message: str,
        *,
        supervisor_pid: int | None = None,
        worker_pid: int | None = None,
    ) -> None:
        super().__init__(
            message,
            failure_category="ipc",
            error_code="EXTRACTION_IPC_ERROR",
            public_message="Document extraction process communication failed.",
            supervisor_pid=supervisor_pid,
            worker_pid=worker_pid,
        )


class ProcessTerminationError(ExtractionProcessError):
    """Raised when a timed-out or failed worker/supervisor cannot be terminated."""

    def __init__(
        self,
        message: str,
        *,
        supervisor_pid: int | None = None,
        worker_pid: int | None = None,
    ) -> None:
        super().__init__(
            message,
            failure_category="termination",
            error_code="PROCESS_TERMINATION_FAILED",
            public_message="Document extraction process cleanup failed.",
            supervisor_pid=supervisor_pid,
            worker_pid=worker_pid,
        )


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


def _get_kernel32():
    """Return kernel32 DLL with explicit 64-bit-safe wintypes signatures."""
    global _KERNEL32_NT
    if _KERNEL32_NT is None:
        from ctypes import wintypes

        dll = ctypes.WinDLL("kernel32", use_last_error=True)
        dll.CreateProcessW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.LPWSTR,
            ctypes.c_void_p,
            ctypes.c_void_p,
            wintypes.BOOL,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.LPCWSTR,
            ctypes.POINTER(STARTUPINFO),
            ctypes.POINTER(PROCESS_INFORMATION),
        ]
        dll.CreateProcessW.restype = wintypes.BOOL

        dll.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        dll.CreateJobObjectW.restype = wintypes.HANDLE

        dll.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        dll.SetInformationJobObject.restype = wintypes.BOOL

        dll.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        dll.AssignProcessToJobObject.restype = wintypes.BOOL

        dll.ResumeThread.argtypes = [wintypes.HANDLE]
        dll.ResumeThread.restype = wintypes.DWORD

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


def _create_windows_suspended(command: list[str], cwd: Path) -> tuple[int, int, int]:
    kernel32 = _get_kernel32()
    startup = STARTUPINFO()
    startup.cb = ctypes.sizeof(STARTUPINFO)
    process_info = PROCESS_INFORMATION()
    command_line = ctypes.create_unicode_buffer(subprocess.list2cmdline(command))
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
    return (
        int(process_info.hProcess),
        int(process_info.hThread),
        int(process_info.dwProcessId),
    )


def _assign_job(process_handle: int) -> int:
    kernel32 = _get_kernel32()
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
    if not kernel32.SetInformationJobObject(
        job, 9, ctypes.byref(info), ctypes.sizeof(info)
    ):
        err = ctypes.get_last_error()
        kernel32.CloseHandle(job)
        raise OSError(err, "SetInformationJobObject failed")
    if not kernel32.AssignProcessToJobObject(job, process_handle):
        err = ctypes.get_last_error()
        kernel32.CloseHandle(job)
        raise OSError(err, "AssignProcessToJobObject failed")
    return int(job)


def _resume(thread_handle: int) -> None:
    kernel32 = _get_kernel32()
    if kernel32.ResumeThread(thread_handle) == 0xFFFFFFFF:
        raise OSError(ctypes.get_last_error(), "ResumeThread failed")


def _windows_process_exit_code(process_handle: int) -> int | None:
    from ctypes import wintypes

    kernel32 = _get_kernel32()
    exit_code = wintypes.DWORD()
    if not kernel32.GetExitCodeProcess(process_handle, ctypes.byref(exit_code)):
        return None
    if int(exit_code.value) == 259:
        return None
    return int(exit_code.value)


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

    supervisor_pid = os.getpid()
    supervisor_start = process_start_time(supervisor_pid)
    if supervisor_start is None:
        queue.put(
            {
                "status": "error",
                "failure_category": "supervisor_startup",
                "error_code": "SUPERVISOR_START_TIME",
                "error": "Unable to verify supervisor process start time.",
                "supervisor_pid": supervisor_pid,
                "worker_token": worker_token,
            }
        )
        return

    request["supervisor_pid"] = supervisor_pid
    request["supervisor_start_time"] = supervisor_start
    request_path.write_text(
        json.dumps(request, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )

    worker = None
    job = None
    process_handle = None
    thread_handle = None
    worker_pid: int | None = None
    resumed = False
    failure_category = "worker_startup"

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
            process_handle, thread_handle, worker_pid = _create_windows_suspended(
                command, BACKEND_DIR
            )
            job = _assign_job(process_handle)
            start_time = process_start_time(worker_pid)
            if start_time is None:
                raise RuntimeError("Unable to verify Windows worker start time.")
            write_registry(
                run_id,
                worker_token,
                worker_pid,
                start_time,
                supervisor_pid,
                supervisor_start,
                int(request["parent_pid"]),
                configured_temp_root,
            )
            _resume(thread_handle)
            resumed = True
            failure_category = "worker_execution"

            while not result_path.exists():
                if time.monotonic() >= deadline:
                    failure_category = "timeout"
                    raise TimeoutError("Extraction timeout exceeded.")
                exit_code = _windows_process_exit_code(process_handle)
                if exit_code is not None:
                    # Allow a brief moment for atomic rename completion
                    time.sleep(0.02)
                    if result_path.exists():
                        break
                    failure_category = "worker_startup"
                    raise RuntimeError(
                        f"Extraction worker exited unexpectedly without a result (exit code {exit_code})."
                    )
                time.sleep(0.01)
        else:
            worker = subprocess.Popen(
                command,
                cwd=BACKEND_DIR,
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            worker_pid = worker.pid
            failure_category = "worker_execution"
            while not result_path.exists():
                if time.monotonic() >= deadline:
                    failure_category = "timeout"
                    raise TimeoutError("Extraction timeout exceeded.")
                if worker.poll() is not None:
                    time.sleep(0.02)
                    if result_path.exists():
                        break
                    failure_category = "worker_startup"
                    raise RuntimeError(
                        f"Extraction worker exited unexpectedly without a result (exit code {worker.returncode})."
                    )
                time.sleep(0.01)

        failure_category = "worker_result"
        raw_result = result_path.read_text(encoding="utf-8")
        parsed_result = json.loads(raw_result)
        if not isinstance(parsed_result, dict):
            raise ValueError("Worker result JSON root was not an object.")
        if parsed_result.get("worker_token") != worker_token:
            raise ValueError("Worker result token mismatch.")

        parsed_result["supervisor_pid"] = supervisor_pid
        parsed_result["worker_pid"] = worker_pid
        if parsed_result.get("status") == "error":
            parsed_result["failure_category"] = "worker_execution"
        queue.put(parsed_result)
    except Exception as exc:
        if isinstance(exc, TimeoutError):
            failure_category = "timeout"
        queue.put(
            {
                "status": "error",
                "failure_category": failure_category,
                "error_code": type(exc).__name__,
                "error": str(exc)[:4000],
                "supervisor_pid": supervisor_pid,
                "worker_pid": worker_pid,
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
        if os.name == "nt":
            kernel32 = _get_kernel32()
            if process_handle is not None and not resumed:
                kernel32.TerminateProcess(process_handle, 1)
            if job is not None:
                kernel32.CloseHandle(job)
            if process_handle is not None:
                kernel32.CloseHandle(process_handle)
            if thread_handle is not None:
                kernel32.CloseHandle(thread_handle)
        cleanup_run_dir(
            run_id,
            worker_token,
            configured_temp_root,
        )


def _error_from_supervisor_message(message: dict) -> ExtractionProcessError:
    category = str(message.get("failure_category") or "worker_execution")
    error_text = str(message.get("error") or "Extraction worker failed.")
    supervisor_pid = message.get("supervisor_pid")
    worker_pid = message.get("worker_pid")
    worker_error_code = message.get("error_code")

    if category == "timeout":
        return ExtractionTimeoutError(
            error_text,
            supervisor_pid=supervisor_pid if isinstance(supervisor_pid, int) else None,
            worker_pid=worker_pid if isinstance(worker_pid, int) else None,
        )
    if category == "supervisor_startup":
        return SupervisorStartupError(
            error_text,
            supervisor_pid=supervisor_pid if isinstance(supervisor_pid, int) else None,
        )
    if category == "worker_startup":
        return WorkerStartupError(
            error_text,
            supervisor_pid=supervisor_pid if isinstance(supervisor_pid, int) else None,
            worker_pid=worker_pid if isinstance(worker_pid, int) else None,
        )
    if category == "worker_result":
        return WorkerResultError(
            error_text,
            supervisor_pid=supervisor_pid if isinstance(supervisor_pid, int) else None,
            worker_pid=worker_pid if isinstance(worker_pid, int) else None,
        )
    return WorkerExecutionError(
        error_text,
        supervisor_pid=supervisor_pid if isinstance(supervisor_pid, int) else None,
        worker_pid=worker_pid if isinstance(worker_pid, int) else None,
        worker_error_code=str(worker_error_code) if worker_error_code else None,
    )


def _cleanup_processes(
    *,
    supervisor,
    supervisor_start_time: str,
    run_id: UUID,
    worker_token: str,
) -> int | None:
    registry = read_registry(run_id, worker_token)
    worker_pid = registry.get("pid") if registry else None
    worker_start = registry.get("process_start_time") if registry else None

    if supervisor.is_alive():
        supervisor.terminate()
    supervisor.join(timeout=5)
    if supervisor.is_alive():
        supervisor.kill()
        supervisor.join(timeout=5)

    if isinstance(worker_pid, int) and isinstance(worker_start, str):
        if process_is_alive(worker_pid, worker_start):
            terminate_worker(worker_pid, worker_start)
        if process_is_alive(worker_pid, worker_start):
            raise ProcessTerminationError(
                "Extraction worker did not terminate.",
                supervisor_pid=supervisor.pid,
                worker_pid=worker_pid,
            )

    if supervisor.pid is not None and process_is_alive(
        supervisor.pid, supervisor_start_time
    ):
        raise ProcessTerminationError(
            "Extraction supervisor did not terminate.",
            supervisor_pid=supervisor.pid,
            worker_pid=worker_pid if isinstance(worker_pid, int) else None,
        )
    return worker_pid if isinstance(worker_pid, int) else None


def run_extraction_process(
    run_id: UUID,
    worker_token: str,
    request: dict,
) -> dict:
    from multiprocessing import get_context

    started_monotonic = time.monotonic()
    context = get_context("spawn")
    queue = context.Queue()
    timeout_seconds = float(settings.extraction_timeout_seconds)
    request["parent_pid"] = os.getpid()
    request["timeout_seconds"] = timeout_seconds
    request["extraction_temp_dir"] = str(settings.extraction_temp_dir)

    supervisor = context.Process(
        target=_supervisor,
        args=(request, queue, run_id, worker_token),
        name=f"terratrace-extraction-supervisor-{run_id}",
    )
    supervisor.start()
    supervisor_pid = supervisor.pid
    supervisor_start_time = (
        process_start_time(supervisor_pid) if supervisor_pid is not None else None
    )
    if supervisor_pid is None or supervisor_start_time is None:
        if supervisor.is_alive():
            supervisor.terminate()
        supervisor.join(timeout=5)
        queue.close()
        queue.cancel_join_thread()
        logger.error(
            "Extraction supervisor failed to verify startup",
            extra={
                "run_id": str(run_id),
                "supervisor_pid": supervisor_pid,
                "failure_category": "supervisor_startup",
            },
        )
        raise SupervisorStartupError(
            "Unable to verify supervisor process start time.",
            supervisor_pid=supervisor_pid,
        )

    wait_deadline = started_monotonic + timeout_seconds + 5.0
    result: dict | None = None
    abnormal_exit = False

    try:
        while True:
            remaining = wait_deadline - time.monotonic()
            if remaining <= 0:
                abnormal_exit = True
                worker_pid = _cleanup_processes(
                    supervisor=supervisor,
                    supervisor_start_time=supervisor_start_time,
                    run_id=run_id,
                    worker_token=worker_token,
                )
                elapsed_ms = int((time.monotonic() - started_monotonic) * 1000)
                logger.error(
                    "Extraction supervisor wait timed out",
                    extra={
                        "run_id": str(run_id),
                        "supervisor_pid": supervisor_pid,
                        "worker_pid": worker_pid,
                        "failure_category": "timeout",
                        "elapsed_ms": elapsed_ms,
                    },
                )
                raise ExtractionTimeoutError(
                    f"Extraction timeout exceeded ({int(timeout_seconds)}s).",
                    supervisor_pid=supervisor_pid,
                    worker_pid=worker_pid,
                )

            try:
                result = queue.get(timeout=min(0.1, remaining))
                break
            except queue_module.Empty:
                if not supervisor.is_alive():
                    try:
                        result = queue.get_nowait()
                        break
                    except queue_module.Empty:
                        abnormal_exit = True
                        worker_pid = _cleanup_processes(
                            supervisor=supervisor,
                            supervisor_start_time=supervisor_start_time,
                            run_id=run_id,
                            worker_token=worker_token,
                        )
                        elapsed_ms = int((time.monotonic() - started_monotonic) * 1000)
                        logger.error(
                            "Extraction supervisor exited without IPC result",
                            extra={
                                "run_id": str(run_id),
                                "supervisor_pid": supervisor_pid,
                                "worker_pid": worker_pid,
                                "failure_category": "ipc",
                                "elapsed_ms": elapsed_ms,
                            },
                        )
                        raise ExtractionIPCError(
                            f"Extraction supervisor exited unexpectedly without a result (exit code {supervisor.exitcode}).",
                            supervisor_pid=supervisor_pid,
                            worker_pid=worker_pid,
                        )
    except ExtractionProcessError:
        abnormal_exit = True
        raise
    except Exception as exc:
        abnormal_exit = True
        _cleanup_processes(
            supervisor=supervisor,
            supervisor_start_time=supervisor_start_time,
            run_id=run_id,
            worker_token=worker_token,
        )
        elapsed_ms = int((time.monotonic() - started_monotonic) * 1000)
        logger.error(
            "Unexpected IPC error waiting for extraction supervisor",
            extra={
                "run_id": str(run_id),
                "supervisor_pid": supervisor_pid,
                "failure_category": "ipc",
                "exception_type": type(exc).__name__,
                "elapsed_ms": elapsed_ms,
            },
        )
        raise ExtractionIPCError(
            f"Extraction IPC failure ({type(exc).__name__}): {exc}",
            supervisor_pid=supervisor_pid,
        ) from exc
    finally:
        if supervisor.is_alive():
            if not abnormal_exit:
                supervisor.join(timeout=2)
            if supervisor.is_alive():
                supervisor.terminate()
                supervisor.join(timeout=5)
                if supervisor.is_alive():
                    supervisor.kill()
                    supervisor.join(timeout=5)
        else:
            supervisor.join(timeout=1)
        cleanup_run_dir(run_id, worker_token)
        queue.close()
        if abnormal_exit:
            queue.cancel_join_thread()
        else:
            queue.join_thread()

    if not isinstance(result, dict):
        raise WorkerResultError(
            "Extraction supervisor returned a non-object result.",
            supervisor_pid=supervisor_pid,
        )

    if result.get("status") == "error":
        mapped_error = _error_from_supervisor_message(result)
        elapsed_ms = int((time.monotonic() - started_monotonic) * 1000)
        logger.error(
            "Document extraction failed",
            extra={
                "run_id": str(run_id),
                "supervisor_pid": mapped_error.supervisor_pid,
                "worker_pid": mapped_error.worker_pid,
                "failure_category": mapped_error.failure_category,
                "exception_type": mapped_error.worker_error_code
                or type(mapped_error).__name__,
                "elapsed_ms": elapsed_ms,
            },
        )
        raise mapped_error

    return result
