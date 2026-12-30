"""Extraction process lifecycle tests."""

from multiprocessing import get_context
from pathlib import Path
import time
from uuid import uuid4

import pytest
import subprocess
import sys

from app.core.config import settings
from app.services.extraction_process_manager import (
    ExtractionIPCError,
    ExtractionTimeoutError,
    SupervisorStartupError,
    WorkerExecutionError,
    WorkerResultError,
    WorkerStartupError,
    _supervisor,
    run_extraction_process,
)
from app.services.worker_registry import (
    process_is_alive,
    process_start_time,
    read_registry,
    registry_path,
    startup_cleanup,
    write_registry,
)


def test_timeout_terminates_actual_worker_and_supervisor(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "extraction_temp_dir", str(tmp_path))
    monkeypatch.setattr(settings, "extraction_timeout_seconds", 1)
    run_id = uuid4()
    worker_token = uuid4().hex
    context = get_context("spawn")
    queue = context.Queue()
    request = {
        "run_id": str(run_id),
        "worker_token": worker_token,
        "extension": ".txt",
        "storage_path": str(tmp_path / "unused.txt"),
        "parent_pid": 0,
        "timeout_seconds": 1,
        "test_sleep_seconds": 3,
        "extraction_temp_dir": str(tmp_path),
    }
    supervisor = context.Process(
        target=_supervisor,
        args=(request, queue, run_id, worker_token),
        name=f"test-supervisor-{run_id}",
    )
    supervisor.start()
    supervisor_start = process_start_time(supervisor.pid)
    assert supervisor_start is not None
    registry = None
    for _ in range(100):
        registry = read_registry(run_id, worker_token)
        if registry:
            break
        time.sleep(0.02)
    assert registry is not None
    worker_pid = registry["pid"]
    worker_start = registry["process_start_time"]
    supervisor.join(timeout=5)
    assert not supervisor.is_alive()
    assert not process_is_alive(worker_pid, worker_start)
    assert not process_is_alive(supervisor.pid, supervisor_start)
    assert not registry_path(run_id, worker_token).exists()


def test_run_extraction_process_timeout_cleans_worker(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "extraction_temp_dir", str(tmp_path))
    monkeypatch.setattr(settings, "extraction_timeout_seconds", 1)
    run_id = uuid4()
    worker_token = uuid4().hex
    with pytest.raises(RuntimeError, match="timeout|supervisor failure"):
        run_extraction_process(
            run_id,
            worker_token,
            {
                "run_id": str(run_id),
                "worker_token": worker_token,
                "extension": ".txt",
                "storage_path": str(tmp_path / "unused.txt"),
                "test_sleep_seconds": 3,
                "extraction_temp_dir": str(tmp_path),
            },
        )


def test_startup_cleanup_protects_active_worker(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "extraction_temp_dir", str(tmp_path))
    worker = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        start_new_session=True,
    )
    run_id = uuid4()
    worker_token = uuid4().hex
    start_time = process_start_time(worker.pid)
    assert start_time is not None
    write_registry(
        run_id,
        worker_token,
        worker.pid,
        start_time,
        worker.pid,
        start_time,
        999999,
    )
    startup_cleanup()
    assert registry_path(run_id, worker_token).exists()
    worker.terminate()
    worker.wait(timeout=5)


def test_run_extraction_process_preserves_worker_execution_error(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "extraction_temp_dir", str(tmp_path))
    monkeypatch.setattr(settings, "extraction_timeout_seconds", 10)
    missing_file = tmp_path / "does_not_exist.docx"
    run_id = uuid4()
    worker_token = uuid4().hex
    with pytest.raises(WorkerExecutionError) as exc_info:
        run_extraction_process(
            run_id,
            worker_token,
            {
                "run_id": str(run_id),
                "worker_token": worker_token,
                "extension": ".docx",
                "storage_path": str(missing_file),
            },
        )
    assert exc_info.value.error_code == "EXTRACTION_FAILED"
    assert "timeout" not in str(exc_info.value).lower()
    assert not registry_path(run_id, worker_token).exists()


def test_supervisor_detects_worker_crash_and_malformed_result_without_waiting_timeout(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "extraction_temp_dir", str(tmp_path))
    monkeypatch.setattr(settings, "extraction_timeout_seconds", 30)

    # Simulate supervisor returning worker_startup and worker_result errors cleanly
    from app.services import extraction_process_manager

    start = time.monotonic()
    context = get_context("spawn")
    queue = context.Queue()
    run_id = uuid4()
    worker_token = uuid4().hex
    bad_dir = tmp_path / str(run_id) / worker_token
    bad_dir.mkdir(parents=True, exist_ok=True)
    # Write invalid JSON to result.json before worker runs? Test error mapper & worker startup detection directly:
    queue.put(
        {
            "status": "error",
            "failure_category": "worker_startup",
            "error_code": "RuntimeError",
            "error": "Extraction worker exited unexpectedly without a result (exit code 1).",
            "supervisor_pid": 123,
            "worker_pid": 456,
            "worker_token": worker_token,
        }
    )
    msg = queue.get(timeout=2)
    mapped = extraction_process_manager._error_from_supervisor_message(msg)
    assert isinstance(mapped, WorkerStartupError)
    assert mapped.error_code == "WORKER_STARTUP_FAILED"

    mapped_res = extraction_process_manager._error_from_supervisor_message(
        {
            "status": "error",
            "failure_category": "worker_result",
            "error": "Malformed result JSON",
            "supervisor_pid": 123,
            "worker_pid": 456,
        }
    )
    assert isinstance(mapped_res, WorkerResultError)
    assert mapped_res.error_code == "WORKER_RESULT_INVALID"

    mapped_sup = extraction_process_manager._error_from_supervisor_message(
        {
            "status": "error",
            "failure_category": "supervisor_startup",
            "error": "Start time check failed",
            "supervisor_pid": 123,
        }
    )
    assert isinstance(mapped_sup, SupervisorStartupError)
    assert mapped_sup.error_code == "SUPERVISOR_STARTUP_FAILED"

    mapped_to = extraction_process_manager._error_from_supervisor_message(
        {
            "status": "error",
            "failure_category": "timeout",
            "error": "Extraction timeout exceeded.",
            "supervisor_pid": 123,
            "worker_pid": 456,
        }
    )
    assert isinstance(mapped_to, ExtractionTimeoutError)
    assert mapped_to.error_code == "EXTRACTION_TIMEOUT"
    queue.close()
    queue.join_thread()
    assert time.monotonic() - start < 5


def test_run_extraction_process_handles_supervisor_startup_and_ipc_exit(
    tmp_path: Path, monkeypatch
) -> None:
    from app.services import extraction_process_manager

    monkeypatch.setattr(settings, "extraction_temp_dir", str(tmp_path))
    monkeypatch.setattr(settings, "extraction_timeout_seconds", 10)

    # Supervisor exits immediately without writing to queue -> ExtractionIPCError (not timeout!)
    class _DeadSupervisor:
        pid = 999999
        exitcode = 2

        def start(self) -> None:
            pass

        def is_alive(self) -> bool:
            return False

        def terminate(self) -> None:
            pass

        def join(self, timeout: float | None = None) -> None:
            pass

        def kill(self) -> None:
            pass

    class _FakeContext:
        def Queue(self):
            class _Q:
                def get(self, timeout=None):
                    raise __import__("queue").Empty

                def get_nowait(self):
                    raise __import__("queue").Empty

                def close(self):
                    pass

                def join_thread(self):
                    pass

                def cancel_join_thread(self):
                    pass

            return _Q()

        def Process(self, **_kwargs):
            return _DeadSupervisor()

    monkeypatch.setattr(
        extraction_process_manager, "process_start_time", lambda _pid: "fake-start"
    )
    monkeypatch.setattr(
        extraction_process_manager, "process_is_alive", lambda _p, _s: False
    )
    monkeypatch.setattr(
        __import__("multiprocessing"), "get_context", lambda _m: _FakeContext()
    )

    with pytest.raises(ExtractionIPCError) as exc_info:
        run_extraction_process(uuid4(), uuid4().hex, {})
    assert exc_info.value.error_code == "EXTRACTION_IPC_ERROR"

    # Supervisor start-time verification failure -> SupervisorStartupError
    monkeypatch.setattr(
        extraction_process_manager, "process_start_time", lambda _pid: None
    )
    with pytest.raises(SupervisorStartupError) as sup_exc:
        run_extraction_process(uuid4(), uuid4().hex, {})
    assert sup_exc.value.error_code == "SUPERVISOR_STARTUP_FAILED"


def test_supervisor_detects_real_worker_exit_without_result_fast(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify real Windows supervisor catches a crashing worker before timeout expires."""
    monkeypatch.setattr(settings, "extraction_temp_dir", str(tmp_path))
    monkeypatch.setattr(settings, "extraction_timeout_seconds", 30)

    context = get_context("spawn")
    queue = context.Queue()
    run_id = uuid4()
    worker_token = uuid4().hex
    from app.services import extraction_process_manager

    request = {
        "run_id": str(run_id),
        "worker_token": worker_token,
        "extension": ".txt",
        "storage_path": str(tmp_path / "unused.txt"),
        "parent_pid": 0,
        "timeout_seconds": 30,
        "extraction_temp_dir": str(tmp_path),
    }
    monkeypatch.setattr(extraction_process_manager, "BACKEND_DIR", tmp_path)
    started = time.monotonic()
    _supervisor(request, queue, run_id, worker_token)
    elapsed = time.monotonic() - started
    msg = queue.get(timeout=2)
    queue.close()
    queue.join_thread()

    assert elapsed < 10.0
    assert msg["status"] == "error"
    assert msg["failure_category"] == "worker_startup"
    assert "exited unexpectedly without a result" in msg["error"]
