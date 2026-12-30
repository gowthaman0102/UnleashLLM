"""Extraction process lifecycle tests."""

from multiprocessing import get_context
from pathlib import Path
import time
from uuid import uuid4

import pytest
import subprocess
import sys

from app.core.config import settings
from app.services.extraction_process_manager import _supervisor, run_extraction_process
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
