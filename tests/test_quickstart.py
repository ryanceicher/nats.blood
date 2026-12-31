"""Run the CLI walkthrough on an isolated JetStream server."""
import base64
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from bench.run import SERVER
from support import CLI, ROOT, execute, server

SCRIPT = ROOT / "tests/quickstart.sh"


def quickstart(binary=SERVER):
    # Check the documented commands against a reviewed executable fixture.
    # Never execute shell commands extracted from Markdown.
    commands = SCRIPT.read_text().split("\n\n", 1)[1]
    if f"```sh\n{commands}```" not in (ROOT / "docs/cli.md").read_text():
        raise ValueError("docs/cli.md and tests/quickstart.sh disagree")
    with tempfile.TemporaryDirectory() as work, server(js=True, binary=binary) as env:
        Path(work, "nats").symlink_to(CLI)
        result = subprocess.run(["bash", "--noprofile", "--norc", "-p", SCRIPT], cwd=work, env={**env, "HOME": work},
                                capture_output=True, timeout=30, text=True)
        if result.returncode:
            raise RuntimeError(f"walkthrough exited {result.returncode}: {result.stderr}")
        info, hello, stream, consumer, ack, delivery, revision, value, receipt, data = result.stdout.splitlines()
        if "jetstream=true" not in info or hello != "hello.blood: Hello from Blood!":
            raise ValueError(f"unexpected Core output {info!r} {hello!r}")
        if json.loads(stream)["config"]["name"] != "ORDERS" or json.loads(consumer)["name"] != "worker":
            raise ValueError("wrong stream or consumer")
        published, message = json.loads(ack), json.loads(delivery)
        if published["stream"] != "ORDERS" or published["seq"] != 1 or published["duplicate"]:
            raise ValueError("expected the first publication to ORDERS")
        message_id = {"name": "Nats-Msg-Id", "value": "order-42"}
        payload = base64.b64decode(message["data_base64"], validate=True)
        if message["subject"] != "orders.created" or message_id not in message["headers"] or payload != b'{"id":42}':
            raise ValueError("the order or its message ID did not round-trip")
        status = execute(env, "js", "consumer", "info", "ORDERS", "worker")
        if json.loads(status.stdout)["ack_floor"]["stream_seq"] != published["seq"]:
            raise ValueError("the server did not confirm the consumer acknowledgment")
        if (revision, value) != ("1", "paid"):
            raise ValueError("wrong order status or KV revision")
        metadata = json.loads(receipt)
        if (metadata["bucket"], metadata["name"], metadata["size"], data) != ("RECEIPTS", "42.txt", 8, "order 42"):
            raise ValueError("receipt metadata or bytes changed")
        return "\n".join([hello, f"ORDERS → worker    {message['subject']} acknowledged at sequence {published['seq']}",
                          f"STATUS             order.42 = {value} (revision {revision})",
                          f"RECEIPTS           {metadata['name']} = {data} ({metadata['size']} bytes)"])


class ReadmeCLI(unittest.TestCase):
    @unittest.skipUnless(os.name == "posix", "walkthrough uses Bash and symbolic links")
    def test_disposable_jetstream_walkthrough(self):
        quickstart()


if __name__ == "__main__":
    print(quickstart())
