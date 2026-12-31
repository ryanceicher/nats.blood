"""The type reference must omit implementation state and preserve defaults."""
import contextlib
import io
import json
import unittest
from unittest.mock import patch

import api
import members


def field(name, ty="u64", doc=""):
    return {"name": name, "ty": ty, "doc": doc}


def describe(kind, source, *fields):
    return members.describe(kind, source, {"doc": "Summary", "member_docs": fields})


class TypeDocs(unittest.TestCase):
    def test_defaults_and_private_fields(self):
        info = describe("struct", """
/// A {pair}.
pub struct Settings {
    /// Commas, brackets [ and } inside comments.
    url: str = "nats://host,a",
    @std.Json(name = "state") priv internal: u64 = 123,
    value: Map<str, u64>,
    retry: Retry = Retry { min: 1, max: 2 },
    handle: fn(u64, u64) -> u64,
}
""", field("url", "str", "Servers"), field("internal", doc="implementation"),
                        field("value", "Map<str, u64>"), field("retry", "Retry"), field("handle", "fn(u64, u64) -> u64"))
        self.assertTrue(info.opaque)
        self.assertEqual(info.members[0].doc, "Servers")
        self.assertEqual([m.declaration for m in info.members], [
            'url: str = "nats://host,a"', "value: Map<str, u64>",
            "retry: Retry = Retry { min: 1, max: 2 }", "handle: fn(u64, u64) -> u64",
        ])

    def test_signature_must_agree_with_source(self):
        for fields in ([], [field("second")], [field("first"), field("extra")]):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                describe("struct", "pub struct Info { first: u64 }", *fields)
        for raw in ("unknown first: u64", "first: Vec<u64", "first: (u64]"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                describe("struct", "pub struct Info { " + raw + " }", field("first"))

    def test_enum_payload(self):
        info = describe("enum", "pub enum Mode { Off, One(str), Pair { a: str, b: str } }",
                        {"name": "Off", "doc": ""}, field("One", "(str)"), field("Pair", "{ a: str, b: str }"))
        self.assertEqual([m.declaration for m in info.members], ["Off", "One(str)", "Pair { a: str, b: str }"])

    def test_service_default(self):
        info = describe("service", """pub service Sender {
    fn write(data: [u8]) fails { Error };
    fn flush()
        needs { Clock } fails { Error } {
        send_request()
    }
}
""", {"name": "flush", "doc": "Flush data."})
        self.assertEqual(info.members[0].declaration, "fn write(data: [u8]) fails { Error }")
        self.assertEqual(info.members[1].declaration, "fn flush() needs { Clock } fails { Error }")
        self.assertIn("Default implementation", info.members[1].doc)

    @patch("members.subprocess.check_output")
    def test_single_lookup(self, show):
        items = [api.Item("One", "struct", "pub struct One", "lib/a.blood", 2)]
        header = {"ok": True, "name": "nats.One", "hash": "abc"}
        source = json.dumps(dict(header, text="pub struct One { x: u64 = 5, priv y: u64 }"))
        sig = dict(header, doc="", member_docs=[field("x"), field("y")])
        show.side_effect = [source, json.dumps(sig)] * 2 + [source, json.dumps(dict(sig, hash="new"))]
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            members.lookup("nats.One.x", items)
            with self.assertRaisesRegex(SystemExit, "No public member"):
                members.lookup("One.y", items)
        self.assertIn("x: u64 = 5", output.getvalue())
        self.assertNotIn("y: u64", output.getvalue())
        with self.assertRaisesRegex(ValueError, "source changed"):
            members.inspect_types(items)


class ApiMap(unittest.TestCase):
    @patch("api.subprocess.check_output")
    @patch("api.Path.read_text")
    def test_qualified_declarations(self, source, listing):
        source.return_value = "namespace nats\npub linear struct Client {}\npub fn Client.open() -> Client {}"
        row = {"visibility": "pub", "file": "lib/client.blood", "kind": "struct",
               "name": "nats.Client", "sig": "pub linear struct nats.Client"}
        listing.return_value = json.dumps({"skipped": 0, "sigs": [
            row, dict(row, kind="impl"), dict(row, visibility="priv"),
            dict(row, kind="fn", name="nats.Client.open", sig="pub fn nats.Client.open() -> nats.Client"),
        ]})
        self.assertEqual(list(api.public_api()), [
            api.Item("Client", "struct", "pub linear struct Client", row["file"], 2),
            api.Item("Client.open", "fn", "pub fn Client.open() -> nats.Client", row["file"], 3),
        ])

    @patch("api.subprocess.check_output")
    def test_refuse_incomplete_or_mismatched_map(self, listing):
        row = {"visibility": "pub", "file": "lib/sample.blood", "kind": "struct",
               "name": "nats.One", "sig": "pub struct nats.Two"}
        for skipped, rows in [(0, []), (1, [row]), (0, [row])]:
            with self.subTest(skipped=skipped, rows=rows):
                listing.return_value = json.dumps({"skipped": skipped, "sigs": rows})
                with self.assertRaisesRegex(ValueError, "blood map"):
                    list(api.public_api())


class ApiReview(unittest.TestCase):
    INDEX = "- [`pub struct Example`](../lib/sample.blood#L1)\n"
    TYPES = """# Public types and defaults

### Example

[`pub struct Example`](../lib/sample.blood#L1)

- `timeout_ms: u64 = 3000` — Timeout in milliseconds.
"""

    def test_ignore_moves_and_documentation(self):
        current = api.contract(self.INDEX, self.TYPES)
        self.assertEqual(current, api.contract(self.INDEX.replace("L1", "L53"),
                                               self.TYPES.replace("milliseconds", "ms")))
        self.assertNotEqual(current, api.contract(self.INDEX, self.TYPES.replace("3000", "5000")))
        self.assertNotEqual(current, api.contract(self.INDEX, self.TYPES + "Other fields are private.\n"))
        self.assertNotEqual(current, api.contract(self.INDEX + "- [`pub fn run()`](a)\n", self.TYPES))

    def test_service_contract(self):
        index = self.INDEX.replace("struct", "service")
        types = self.TYPES.replace("timeout_ms: u64 = 3000", "fn wait(ms: u64)").replace("struct", "service")
        with_default = types.replace("Timeout in milliseconds.", "Default implementation available.")
        self.assertNotEqual(api.contract(index, types), api.contract(index, with_default))

    def test_incomplete_snapshot(self):
        with self.assertRaises(ValueError):
            api.contract(self.INDEX, self.TYPES.replace("### Example", "### Missing"))


if __name__ == "__main__":
    unittest.main()
