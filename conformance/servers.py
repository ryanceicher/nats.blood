"""Restartable loopback NATS servers for use by the Blood test process."""
import os
import select
import signal
import subprocess
import time
from contextlib import ExitStack, contextmanager
from tempfile import TemporaryFile

from bench.run import local_env
from broker import Broker, reserve_port

ACCOUNTS = """
accounts {
    SYS: {users: [{user: sys, password: pass}]}
    APP: {users: [{user: app, password: pass}]}
}
system_account: SYS
"""


def account(name):
    return f"accounts {{ {name}: {{users: [{{user: app, password: pass}}]}} }}"


@contextmanager
def managed(tmp, count=1, *, clustered=False, js=False, extra="", configs=None, initial=None,
            on_control=None, custom_env=None, on_ready=None):
    """Delay or restart individual nodes with the same storage and ports."""
    with ExitStack() as stack:
        routes = [reserve_port(stack) for _ in range(count)] if clustered else []
        nodes = []
        for i in range(count):
            config = configs[i] if configs else extra
            if "websocket" in config and "port: -1" in config:
                config = config.replace("port: -1", f"port: {reserve_port(stack)}", 1)
            node = Broker(tmp, i, reserve_port(stack), config, routes, js)
            nodes.append(node)
            stack.callback(node.stop)
            node.start()
        if initial is not None:
            for n in nodes[initial:]:
                n.stop()
        env = local_env(nodes[0].addr)
        env.update({f"PORT_ADDR_{i}": n.addr for i, n in enumerate(nodes)})
        env.update({f"PORT_WS_{i}": n.ports["websocket"][0] for i, n in enumerate(nodes)
                    if "websocket" in n.ports})
        env.update(custom_env or {})
        if on_ready:
            on_ready(nodes, env)

        def control(cmd):
            if on_control and on_control(cmd, nodes):
                return
            op, idx = cmd.split()
            node = nodes[int(idx)]
            if op in ("pause", "resume"):
                node.proc.send_signal(signal.SIGSTOP if op == "pause" else signal.SIGCONT)
                # kill(2) only queues the signal. A reply before SIGSTOP
                # reaches every thread can turn a deadline test into a real
                # API response. Observe this specific child changing state.
                flags = os.WSTOPPED if op == "pause" else os.WCONTINUED
                deadline = time.monotonic() + 3
                while os.waitid(os.P_PID, node.proc.pid, flags | os.WNOHANG) is None:
                    if node.proc.poll() is not None or time.monotonic() >= deadline:
                        raise RuntimeError(f"broker {idx} did not acknowledge {op}")
                    time.sleep(0.001)
                return
            if op in ("stop", "restart"):
                node.stop()
            if op in ("start", "restart"):
                node.start()
            if op not in ("stop", "restart", "start"):
                raise ValueError(cmd)
        yield env, control


def controlled(binary, key, tmp, timeout, env, control):
    """Synchronize failure injection with actual client milestones over pipes."""
    start = time.monotonic()
    # Each concurrent Next reader can block in a different acknowledgement.
    # Leave a worker each for the receiver, connection driver and caller.
    threads = {
        "jetstream/test/publish.TestPublishAsyncResetPendingOnReconnect": "16",
        "jetstream/test/pull.TestPullConsumerMessages": "53",
    }.get(key, "4")
    # A large table can emit many diagnostics while waiting for the next
    # control reply. A separate stderr pipe would fill and stall the client.
    with TemporaryFile(dir=tmp) as errors, subprocess.Popen(
        [binary, key], cwd=tmp, env=dict(env, BLOOD_THREADS=threads),
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors, bufsize=0
    ) as proc:
        output = bytearray()
        offset = 0
        try:
            while True:
                budget = timeout - (time.monotonic() - start)
                if budget <= 0 or not select.select([proc.stdout], [], [], budget)[0]:
                    raise subprocess.TimeoutExpired(proc.args, timeout)
                chunk = proc.stdout.read(16384)
                if not chunk:
                    break
                output.extend(chunk)
                while (end := output.find(b"\n", offset)) != -1:
                    line = output[offset:end]
                    offset = end + 1
                    if line.startswith(b"CONTROL "):
                        control(line[8:].decode().strip())
                        proc.stdin.write(b"+\n")
            proc.wait(timeout=max(0.1, timeout - (time.monotonic() - start)))
            errors.seek(0)
            return subprocess.CompletedProcess(proc.args, proc.returncode, bytes(output), errors.read())
        except subprocess.TimeoutExpired as exc:
            errors.seek(0)
            raise subprocess.TimeoutExpired(proc.args, timeout, bytes(output), errors.read()) from exc
        finally:
            if proc.poll() is None:
                proc.kill()
