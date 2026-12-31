"""Local broker processes with stable client and route ports across restarts."""
import json
import signal
import socket
import subprocess
import sys
import time
from urllib.request import ProxyHandler, build_opener

from bench.run import SERVER, local_env


def monitor(url, path):
    with build_opener(ProxyHandler({})).open(url + path, timeout=2) as response:
        return json.load(response)


def eventually(probe, timeout=12):
    end = time.monotonic() + timeout
    last = None
    while time.monotonic() < end:
        try:
            result = probe()
            if result:
                return result
        except (AssertionError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
            last = exc
        time.sleep(0.04)
    raise TimeoutError(f"cluster did not settle in {timeout}s ({last})")


def reserve_port(stack):
    # Leave a non-listening TCP socket bound across restarts. Linux keeps
    # the port out of ephemeral allocation but allows nats-server's explicit
    # SO_REUSEADDR listener to bind. Clients still get ECONNREFUSED while
    # the broker is down. A listener here would invalidate outage tests.
    held = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
    held.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    held.bind(("127.0.0.1", 0))
    port = held.getsockname()[1]
    # Winsock rejects the broker bind while another socket holds the port.
    if sys.platform != "linux":
        held.close()
    return port


class Broker:
    def __init__(self, tmp, index, port, extra="", routes=(), js=False, *,
                 name=None, binary=SERVER, cpus=None, go_threads=2):
        self.name = name or f"port{index}"
        self.binary = binary
        self.cpus = cpus
        self.go_threads = go_threads
        self.directory = tmp / self.name
        self.directory.mkdir()
        self.log = self.directory / "server.log"
        self.config = self.directory / "server.conf"
        self.port = port
        self.proc = None
        self.extra = extra
        self.base = f'host: "127.0.0.1"\nserver_name: "{self.name}"\n'
        if js:
            store = (self.directory / "store").as_posix()
            self.base += f'jetstream {{store_dir: "{store}", max_mem_store: 128MB, max_file_store: 512MB}}\n'
        if routes:
            peers = [f"nats://127.0.0.1:{r}" for r in routes if r != routes[index]]
            self.base += f'cluster {{host: "127.0.0.1", port: {routes[index]}, name: "LOCAL", routes: {json.dumps(peers)}}}\n'

    @property
    def addr(self):
        return f"127.0.0.1:{self.port}"

    @property
    def env(self):
        return local_env(self.addr)

    def check(self):
        if self.proc is None:
            raise RuntimeError(f"{self.name} is stopped")
        if self.proc.poll() is not None:
            raise RuntimeError(self.log.read_text()[-1800:] if self.log.exists() else "server exited")

    def write(self):
        self.config.write_text(self.base + self.extra + "\n")

    def reload(self, config):
        self.extra = config
        self.write()
        subprocess.run([self.binary, "-c", self.config, "-t"], check=True, capture_output=True)
        offset = self.log.stat().st_size
        self.proc.send_signal(signal.SIGHUP)
        eventually(lambda: b"Reloaded server configuration" in self.log.read_bytes()[offset:], 3)

    def start(self, *, binary=None):
        if self.proc is not None:
            raise ValueError("broker already started")
        if binary is not None:
            self.binary = binary
        self.write()
        cmd = [self.binary, "-c", self.config, "-p", str(self.port),
               "--ports_file_dir", self.directory, "-l", self.log]
        if self.cpus:
            cmd = ["taskset", "--cpu-list", ",".join(map(str, self.cpus)), *cmd]
        env = self.env
        if self.go_threads is not None:
            env["GOMAXPROCS"] = str(self.go_threads)
        self.proc = subprocess.Popen(cmd, env=env)
        ports = self.directory / f"{self.binary.name}_{self.proc.pid}.ports"

        def ready():
            self.check()
            return int(json.loads(ports.read_text())["nats"][0].rsplit(":", 1)[1])

        if eventually(ready, 5) != self.port:
            raise RuntimeError(f"{self.name} did not use its reserved client port")
        self.ports = json.loads(ports.read_text())

    def stop(self):
        if self.proc is None:
            return
        if self.proc.poll() is None and hasattr(signal, "SIGCONT"):
            self.proc.send_signal(signal.SIGCONT)
        self.proc.terminate()
        try:
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.proc = None
