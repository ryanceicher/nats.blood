"""Typed Blood JSON and nats.go's legacy JSON encoder on the same wire."""
import unittest

from support import GO, VERIFY, execute, server, worker


class Json(unittest.TestCase):
    def test_jetstream_models_preserve_go_wire_values(self):
        with server() as env, worker(env, "serve-models", binary=VERIFY, ready=b"ready"):
            execute(env, "models", binary=GO)

    def test_registered_encoder_callbacks(self):
        with server() as env:
            execute(env, "shared-encoded", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_typed_request_reply(self):
        for responder, requester in ((VERIFY, GO), (GO, VERIFY)):
            with self.subTest(server=responder.name), server() as env, worker(
                env, "serve-json", binary=responder, ready=b"ready"
            ):
                execute(env, "request-json", binary=requester)

    def test_typed_stores(self):
        for mode in ("js-json", "shared-json"):
            with self.subTest(mode=mode), server(js=True) as env:
                execute(env, mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict")
