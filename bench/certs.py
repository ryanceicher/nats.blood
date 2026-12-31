"""Ephemeral loopback certificates for integration tests and benchmarks."""
import os
import subprocess
from pathlib import Path


def certificates(root, *, server_san="DNS:localhost,IP:127.0.0.1", server_ca=False):
    def openssl(*args):
        env = os.environ.copy()
        if "BENCH_OPENSSL_CONF" in env:
            env["OPENSSL_CONF"] = env["BENCH_OPENSSL_CONF"]
        subprocess.run([env.get("BENCH_OPENSSL", "openssl"), *args], cwd=root, env=env, check=True, capture_output=True)

    def private(name):
        openssl("genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256",
                "-out", f"{name}.key")

    private("ca")
    openssl("req", "-new", "-x509", "-days", "2", "-subj", "/CN=NATS Test Root",
            "-key", "ca.key", "-out", "ca.crt", "-addext", "basicConstraints=critical,CA:true")
    for name in ["server", "client"]:
        private(name)
        openssl("req", "-new", "-subj", f"/CN={name}", "-key", f"{name}.key",
                "-out", f"{name}.csr")
        ca = "TRUE" if name == "server" and server_ca else "FALSE"
        ext = f"basicConstraints=CA:{ca}\nextendedKeyUsage={name}Auth\n"
        # Distinguish roots with the same subject during trust rotation.
        ext += "authorityKeyIdentifier=keyid:always\n"
        if name == "server" and server_san:
            ext += f"subjectAltName={server_san}\n"
        (root / "extensions").write_text(ext)
        openssl("x509", "-req", "-days", "2", "-in", f"{name}.csr", "-CA", "ca.crt",
                "-CAkey", "ca.key", "-CAcreateserial", "-out", f"{name}.crt",
                "-extfile", "extensions")


def tls_config(root, extra=""):
    root = Path(root).as_posix()
    return f"""tls {{
        cert_file: "{root}/server.crt"
        key_file: "{root}/server.key"
        ca_file: "{root}/ca.crt"
        {extra}
    }}"""
