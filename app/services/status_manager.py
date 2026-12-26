import socket
import subprocess
import threading
import time
from urllib.parse import urlsplit
from app.services.hbbs_online import query


def peer_id(value):
    return "".join(str(value).split())


class StatusManager:
    # A snapshot is valid only for this server and current list generation.
    def __init__(self, server_host, interval_s=6):
        raw = server_host.strip()
        if raw.count(":") > 1 and "[" not in raw and "://" not in raw:
            raw = "[" + raw + "]"
        url = urlsplit(raw if "://" in raw else "//" + raw)
        if not url.hostname or url.username or url.path not in ("", "/"):
            raise ValueError("Invalid ID server")
        self.host = url.hostname
        self.port = (21116 if url.port is None else url.port) - 1
        if self.port < 1:
            raise ValueError("Invalid ID server port")
        self.interval = interval_s
        self.lock = threading.Lock()
        self.changed = threading.Event()
        self.closed = threading.Event()
        self.ids = ()
        self.states = {}
        self.generation = 0
        self.thread = None

    def set_peer_ids(self, peer_ids):
        values = dict.fromkeys(peer_id(x) for x in peer_ids)
        ids = tuple(v for v in values if v.isascii() and v.isdigit() and len(v)<=16)
        with self.lock:
            if ids != self.ids:
                self.generation += 1
                self.ids = ids
                self.states = {k:self.states[k] for k in ids if k in self.states}
                self.changed.set()

    def get_cached_status(self, value):
        with self.lock:
            state, stamp = self.states.get(peer_id(value), (None, 0))
            return state if time.monotonic()-stamp < self.interval*2 else None

    def _poll_once(self):
        with self.lock:
            ids, generation = self.ids, self.generation
        for i in range(0,len(ids),128):
            batch = ids[i:i+128]
            try:
                result = query(self.host, self.port, "", batch, timeout=2)
            except (OSError, ValueError):
                result = {}
            with self.lock:
                if self.closed.is_set() or generation != self.generation:
                    return
                now = time.monotonic()
                self.states.update({k:(result.get(k),now) for k in batch})

    def start(self):
        if self.thread is not None:
            return
        def loop():
            while not self.closed.is_set():
                self.changed.clear()
                self._poll_once()
                self.changed.wait(self.interval)
        self.thread = threading.Thread(target=loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.closed.set()
        self.changed.set()


def ping_host(host: str) -> bool:
    """Run one Windows ping as a small fallback."""
    try:
        host = (host or "").strip()
        if not host:
            return False
        result = subprocess.run(
            ["ping", "-n", "1", "-w", "800", host],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return result.returncode == 0
    except Exception:
        return False


def tcp_check(host: str, port: int) -> bool:
    try:
        host = (host or "").strip()
        if not host:
            return False
        if not isinstance(port, int) or port <= 0:
            return False
        with socket.create_connection((host, port), timeout=1):
            return True
    except Exception:
        return False
