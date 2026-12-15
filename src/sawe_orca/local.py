"""POSIX local durable one-shot journal. No automatic release or retry."""
import fcntl
import json
import os
from pathlib import Path
from contextlib import contextmanager


class Journal:
    def __init__(self, directory: Path):
        self.directory = directory

    @contextmanager
    def locked(self):
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (self.directory / "lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)

    def read(self):
        path = self.directory / "journal.json"
        return json.loads(path.read_text()) if path.exists() else {}

    def write(self, data):
        tmp = self.directory / "journal.tmp"
        with tmp.open("w") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.directory / "journal.json")
        fd = os.open(self.directory, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
