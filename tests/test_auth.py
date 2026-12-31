"""Authenticating against ephemeral Go-generated NKeys and JWT accounts."""
import os
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path

from bench.run import EXE
from support import ROOT, VERIFY, execute, server


class Authentication(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        subprocess.run([ROOT / f"bench/bin/authfixture{EXE}"], cwd=self.root, check=True)

    def nkey_config(self, name):
        public = (self.root / f"{name}.pub").read_text()
        return f"authorization {{ users: [{{ nkey: {public} }}] }}"

    def test_user_seed_and_application_signer(self):
        with server(config=self.nkey_config("one")) as env:
            env["NATS_NKEY"] = str(self.root / "one.nk")
            execute(env, "demo")
            execute(env, "auth-external", binary=VERIFY)
            execute(env, "demo", NATS_NKEY=str(self.root / "one.creds"))
            execute(env, "info", NATS_NKEY=str(self.root / "two.nk"), error=b"Authentication")

    def test_file_rotation_on_reconnect(self):
        with server(config=self.nkey_config("one")) as first, server(config=self.nkey_config("two")) as second:
            execute(first, "auth-rotation", binary=VERIFY,
                    NATS_ADDR=first["NATS_ADDR"] + "," + second["NATS_ADDR"],
                    NATS_NKEY=str(self.root / "one.nk"),
                    NATS_NEXT_NKEY=str(self.root / "two.nk"))

    def test_operator_and_user_jwt(self):
        with server(config=(self.root / "jwt.conf").read_text()) as env:
            creds = self.root / "one.creds"
            execute(env, "demo", NATS_CREDS=str(creds))
            creds.write_bytes(creds.read_bytes().replace(b"\n", b"\r\n"))
            execute(env, "demo", NATS_CREDS=str(creds))
            env["NATS_CREDS"] = str(self.root / "one.jwt")
            execute(env, "demo", NATS_NKEY=str(self.root / "one.nk"))
            execute(env, "demo", NATS_NKEY=str(self.root / "two.nk"), error=b"Authentication")
            execute(env, "info", error=b"Authentication")

    def test_reject_bad_inputs_without_disclosing_them(self):
        seed = (self.root / "one.nk").read_bytes()
        corrupt = seed[:8] + (b"A" if seed[8] != ord("A") else b"B") + seed[9:]
        bad = self.root / "invalid"
        with server(config=self.nkey_config("one")) as env:
            for value in [corrupt, b"short", b"SU!" + b"0" * 55, b"X" * 65537,
                          (self.root / "one.creds").read_bytes() * 2, b"\0" * 58]:
                bad.write_bytes(value)
                err = execute(env, "info", error=b"Authentication", NATS_NKEY=str(bad)).stderr
                self.assertNotIn(seed, err)
                self.assertNotIn(value, err)
                self.assertNotIn(str(self.root).encode(), err)
            env["NATS_NKEY"] = str(self.root / "one.nk")
            execute(env, "info", NATS_TOKEN="conflicting-token", error=b"Invalid")
            execute(env, "info", NATS_ADDR="nats://x:y@" + env["NATS_ADDR"], error=b"Invalid")
            execute(env, "info", NATS_CREDS=str(bad), error=b"Authentication")
        with server() as env:
            execute(env, "info", NATS_NKEY=str(self.root / "one.nk"), error=b"server nonce")


    def test_memory_credentials_and_seed(self):
        seed = str(self.root / "one.nk")
        with server(config=self.nkey_config("one")) as env:
            execute(env, "auth-split", binary=VERIFY, NATS_NKEY=seed)
        with server(config=(self.root / "jwt.conf").read_text()) as env:
            execute(env, "auth-memory", binary=VERIFY, NATS_CREDS=str(self.root / "one.creds"))
            execute(env, "auth-split", binary=VERIFY, NATS_NKEY=seed, NATS_CREDS=str(self.root / "one.jwt"))

    def test_application_login_per_server(self):
        with server(flags=["--auth", "first-token"]) as first, server(
                flags=["--user", "second-user", "--pass", "second-password"]) as second:
            execute(first, "auth-callback", binary=VERIFY, NATS_FIRST="nats://" + first["NATS_ADDR"],
                    NATS_ADDR=first["NATS_ADDR"] + "," + second["NATS_ADDR"])

    def test_stalled_backup_preserves_credential_error(self):
        # Complete TCP establishment but withhold INFO so the dial times out
        # independently of how quickly the OS refuses a closed port.
        with server() as env, socket.create_server(("127.0.0.1", 0)) as stalled:
            stalled.settimeout(2)
            address = "127.0.0.1:%d" % stalled.getsockname()[1]
            for servers, error in [(address, b"Timeout"),
                                   (env["NATS_ADDR"] + "," + address, b"cannot open credentials")]:
                with self.subTest(servers=servers):
                    execute(env, "info", NATS_ADDR=servers, NATS_NO_RANDOMIZE="1", NATS_CONNECT_TIMEOUT_MS="250",
                            NATS_CREDS=str(self.root / "missing.creds"), error=error)
                    stalled.accept()[0].close()

    def test_token_in_user_home(self):
        with server(flags=["--auth", "fixture-token"]) as env:
            home = self.root / "client profile 雪"
            home.mkdir()
            (home / "token").write_bytes(b"fixture-token\r\n")
            env["HOME"] = str(home)
            prefixes = ["~/", "$HOME/"]
            if os.name == "nt":
                env["USERPROFILE"] = str(home)
                env["HOME"] = str(self.root)
                prefixes += ["~\\", "$HOME\\"]
            for prefix in prefixes:
                with self.subTest(prefix=prefix):
                    execute(env, "demo", NATS_TOKEN_FILE=prefix + "token")

    def test_token_file_rotation(self):
        token, rotated = self.root / "one.token", self.root / "two.token"
        token.write_text("one-value\n")
        rotated.write_text("two-value\r\n")
        with server(flags=["--auth", "one-value"]) as first, server(flags=["--auth", "two-value"]) as second:
            execute(first, "info", NATS_TOKEN_FILE=str(token))
            execute(first, "info", NATS_TOKEN_FILE=str(token), NATS_TOKEN="conflict", error=b"Invalid")
            execute(first, "auth-token-file", binary=VERIFY, NATS_NKEY=str(token), NATS_NEXT_NKEY=str(rotated),
                    NATS_ADDR=first["NATS_ADDR"] + "," + second["NATS_ADDR"])
            execute(second, "demo", NATS_TOKEN_FILE=str(token))
            token.write_bytes(b"\xff\xfe")
            execute(second, "demo", NATS_TOKEN_FILE=str(token), error=b"Authentication")
