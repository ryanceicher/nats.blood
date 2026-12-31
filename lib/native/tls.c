// AWS-LC record adapter only. Blood owns the socket, deadlines, protocol
// negotiation, and all retry decisions. Memory BIOs avoid socket callbacks.
#include <stdint.h>
#include <limits.h>
#include <string.h>
#include <openssl/ssl.h>
#include <openssl/err.h>
#include <openssl/x509v3.h>
#include <openssl/pem.h>
#include <openssl/pool.h>

#if !defined(OPENSSL_IS_AWSLC) || !defined(BORINGSSL_PREFIX) || defined(OPENSSL_NO_THREADS)
#error "TLS requires the threaded, prefixed AWS-LC archive in lib/package.blood"
#endif

static SSL *connection(uint64_t handle) {
    return (SSL *)(uintptr_t)handle;
}

static int no_password(char *buf, int size, int writing, void *userdata) {
    (void)buf;
    (void)size;
    (void)writing;
    (void)userdata;
    return 0;
}

static int copy_text(char *to, size_t capacity, const unsigned char *p, size_t n) {
    if (n >= capacity || (n && (!p || memchr(p, 0, n)))) return 0;
    if (n) memcpy(to, p, n);
    to[n] = 0;
    return 1;
}

// Certificate and key bytes are borrowed from Blood only during this call.
// SSL_CTX takes references to the parsed objects. Do not install the client
// chain as trust anchors, and do not fall back to system roots on bad input.
static int load_certs(SSL_CTX *ctx, const unsigned char *data, size_t len, int roots) {
    if (!len || len > INT_MAX || !data) return 0;
    BIO *bio = BIO_new_mem_buf(data, (int)len);
    if (!bio) return 0;
    int ok = 0;
    unsigned count = 0;
    while (BIO_ctrl_pending(bio) > 0) {
        ERR_clear_error();
        X509 *cert = PEM_read_bio_X509_AUX(bio, NULL, no_password, NULL);
        if (!cert) {
            unsigned long err = ERR_peek_last_error();
            if (ERR_GET_LIB(err) != ERR_LIB_PEM ||
                ERR_GET_REASON(err) != PEM_R_NO_START_LINE || !BIO_eof(bio)) goto done;
            ERR_clear_error();
            break;
        }
        int added;
        if (roots) added = X509_STORE_add_cert(SSL_CTX_get_cert_store(ctx), cert);
        else if (count == 0) added = SSL_CTX_use_certificate(ctx, cert);
        else added = SSL_CTX_add1_chain_cert(ctx, cert);
        X509_free(cert);
        if (added != 1) goto done;
        count++;
    }
    ok = count != 0;
done:
    BIO_free(bio);
    return ok;
}

static int load_key(SSL_CTX *ctx, const unsigned char *data, size_t len) {
    if (!len || len > INT_MAX || !data) return 0;
    BIO *bio = BIO_new_mem_buf(data, (int)len);
    if (!bio) return 0;
    EVP_PKEY *key = PEM_read_bio_PrivateKey(bio, NULL, no_password, NULL);
    BIO_free(bio);
    if (!key) return 0;
    int ok = SSL_CTX_use_PrivateKey(ctx, key) && SSL_CTX_check_private_key(ctx);
    EVP_PKEY_free(key);
    return ok;
}

// Match OS distrust by the signed certificate body, as Blood's TrustStore
// does. A different encoding of the outer signature must not change policy.
static CRYPTO_BUFFER *cert_body(X509 *cert) {
    unsigned char *der = NULL;
    int len = i2d_X509_tbs(cert, &der);
    CRYPTO_BUFFER *body = len > 0 ? CRYPTO_BUFFER_new(der, (size_t)len, NULL) : NULL;
    OPENSSL_free(der);
    return body;
}

static int allowed(X509 *cert, const STACK_OF(CRYPTO_BUFFER) *denied) {
    if (!denied) return 1;
    CRYPTO_BUFFER *body = cert_body(cert);
    if (!body) return 0;
    size_t size = CRYPTO_BUFFER_len(body);
    int ok = 1;
    for (size_t i = 0; i < sk_CRYPTO_BUFFER_num(denied); i++) {
        const CRYPTO_BUFFER *entry = sk_CRYPTO_BUFFER_value(denied, i);
        if (size == CRYPTO_BUFFER_len(entry) &&
            !memcmp(CRYPTO_BUFFER_data(body), CRYPTO_BUFFER_data(entry), size)) {
            ok = 0;
            break;
        }
    }
    CRYPTO_BUFFER_free(body);
    return ok;
}

// Run AWS-LC's entire verification first, including the reference identity.
// Apply the host policy to the selected path before sending client credentials.
static int verify_chain(X509_STORE_CTX *ctx, void *unused) {
    (void)unused;
    if (X509_verify_cert(ctx) != 1) return 0;
    SSL *ssl = X509_STORE_CTX_get_ex_data(ctx, SSL_get_ex_data_X509_STORE_CTX_idx());
    const STACK_OF(X509) *chain = X509_STORE_CTX_get0_chain(ctx);
    if (!ssl || !chain || !sk_X509_num(chain)) {
        X509_STORE_CTX_set_error(ctx, X509_V_ERR_APPLICATION_VERIFICATION);
        return 0;
    }
    for (size_t i = 0; i < sk_X509_num(chain); i++) {
        X509 *cert = sk_X509_value(chain, i);
        uint32_t flags = X509_get_extension_flags(cert);
        if ((flags & EXFLAG_INVALID) || (!!(flags & EXFLAG_CA) != (i != 0))) {
            X509_STORE_CTX_set_error(ctx, i ? X509_V_ERR_INVALID_CA : X509_V_ERR_INVALID_NON_CA);
            return 0;
        }
        if (!allowed(cert, SSL_get_app_data(ssl))) {
            X509_STORE_CTX_set_error(ctx, X509_V_ERR_CERT_REJECTED);
            return 0;
        }
    }
    return 1;
}

// Import one OS store entry. Ignore unusable anchors, but a distrust entry
// must always be enforceable. Nothing borrowed from Blood outlives this call.
int32_t bn_tls_add_der(uint64_t handle, const uint8_t *der, size_t n, int32_t ca_only, int32_t deny) {
    SSL *ssl = connection(handle);
    int result = deny ? -1 : 0;
    if (!n || n > LONG_MAX) return result;
    ERR_clear_error();
    const uint8_t *p = der;
    X509 *cert = d2i_X509(NULL, &p, (long)n);
    if (!cert || p != der + n) goto done;
    if (deny) {
        STACK_OF(CRYPTO_BUFFER) *entries = SSL_get_app_data(ssl);
        if (!entries) {
            entries = sk_CRYPTO_BUFFER_new_null();
            if (!entries || !SSL_set_app_data(ssl, entries)) {
                sk_CRYPTO_BUFFER_free(entries);
                goto done;
            }
        }
        CRYPTO_BUFFER *body = cert_body(cert);
        if (!body || !sk_CRYPTO_BUFFER_push(entries, body)) {
            CRYPTO_BUFFER_free(body);
            goto done;
        }
        result = 1;
    } else {
        uint32_t flags = X509_get_extension_flags(cert);
        if (flags & EXFLAG_INVALID) goto done;
        if (ca_only && (!(flags & EXFLAG_SI) || !(flags & EXFLAG_CA) || X509_check_ca(cert) != 1)) goto done;
        X509_STORE *store = SSL_CTX_get_cert_store(SSL_get_SSL_CTX(ssl));
        result = X509_STORE_add_cert(store, cert) == 1 ? 1 : -1;
    }
done:
    X509_free(cert);
    ERR_clear_error();
    return result;
}

uint64_t bn_tls_new(const unsigned char *hostname, size_t hostname_len,
                    const unsigned char *roots, size_t roots_len,
                    const unsigned char *cert, size_t cert_len,
                    const unsigned char *key, size_t key_len, int32_t is_ip, int32_t tls13) {
    char host[256];
    if (!hostname_len || !copy_text(host, sizeof host, hostname, hostname_len)) return 0;
    if (host[0] == '.' || strchr(host, '*')) return 0;
    if (!!cert_len != !!key_len) return 0;
    ERR_clear_error();
    SSL_CTX *ctx = SSL_CTX_new(TLS_client_method());
    SSL *ssl = NULL;
    if (!ctx) return 0;
    SSL_CTX_set_verify(ctx, SSL_VERIFY_PEER, NULL);
    SSL_CTX_set_cert_verify_callback(ctx, verify_chain, NULL);
    SSL_CTX_set_default_passwd_cb(ctx, no_password);
    if (!SSL_CTX_set_min_proto_version(ctx, tls13 ? TLS1_3_VERSION : TLS1_2_VERSION)) goto fail;
    SSL_CTX_set_session_cache_mode(ctx, SSL_SESS_CACHE_OFF);
    SSL_CTX_set_options(ctx, SSL_OP_NO_TICKET);
    // Without a PEM bundle, start empty. Blood supplies OS anchors as DER.
    if (roots_len && !load_certs(ctx, roots, roots_len, 1)) goto fail;
    if (cert_len && (!load_certs(ctx, cert, cert_len, 0) || !load_key(ctx, key, key_len))) goto fail;
    ssl = SSL_new(ctx);
    if (!ssl) goto fail;
    // RFC 9525 requires a subjectAltName, even for a matching common name.
    SSL_set_hostflags(ssl, X509_CHECK_FLAG_NO_PARTIAL_WILDCARDS | X509_CHECK_FLAG_NEVER_CHECK_SUBJECT);
    if (is_ip) {
        if (!X509_VERIFY_PARAM_set1_ip_asc(SSL_get0_param(ssl), host)) goto fail;
    } else {
        if (!SSL_set1_host(ssl, host)) goto fail;
        if (!SSL_set_tlsext_host_name(ssl, host)) goto fail;
    }
    BIO *input = BIO_new(BIO_s_mem());
    BIO *output = BIO_new(BIO_s_mem());
    if (!input || !output) {
        BIO_free(input);
        BIO_free(output);
        goto fail;
    }
    SSL_set0_rbio(ssl, input);
    SSL_set0_wbio(ssl, output);
    SSL_set_connect_state(ssl);
    SSL_CTX_free(ctx);
    return (uint64_t)(uintptr_t)ssl;
fail:
    SSL_free(ssl);
    SSL_CTX_free(ctx);
    ERR_clear_error();
    return 0;
}

// Nonnegative counts indicate success. Zero is an orderly EOF for reads.
static int32_t translate(SSL *ssl, int ret) {
    switch (SSL_get_error(ssl, ret)) {
    case SSL_ERROR_WANT_READ: return -2;
    case SSL_ERROR_WANT_WRITE: return -3;
    case SSL_ERROR_ZERO_RETURN: return 0;
    default: return -1;
    }
}

int32_t bn_tls_handshake(uint64_t handle) {
    SSL *s = connection(handle);
    ERR_clear_error();
    int rc = SSL_do_handshake(s);
    if (rc != 1) return translate(s, rc);
    return SSL_get_verify_result(s) == X509_V_OK && SSL_get0_peer_certificate(s) ? 1 : -1;
}

int32_t bn_tls_feed(uint64_t handle, const uint8_t *src, size_t n) {
    if (n > INT_MAX) return -1;
    return BIO_write(SSL_get_rbio(connection(handle)), src, (int)n);
}

uint64_t bn_tls_pending_output(uint64_t handle) {
    return BIO_ctrl_pending(SSL_get_wbio(connection(handle)));
}

int32_t bn_tls_drain(uint64_t handle, uint8_t *dst, size_t n) {
    if (!n || n > INT_MAX) return -1;
    return BIO_read(SSL_get_wbio(connection(handle)), dst, (int)n);
}

int32_t bn_tls_write(uint64_t handle, const uint8_t *src, size_t n) {
    SSL *s = connection(handle);
    size_t done = 0;
    ERR_clear_error();
    int rc = SSL_write_ex(s, src, n, &done);
    if (rc != 1) return translate(s, rc);
    return done > INT_MAX ? -1 : (int32_t)done;
}

int32_t bn_tls_read(uint64_t handle, uint8_t *dst, size_t n) {
    SSL *s = connection(handle);
    size_t done = 0;
    ERR_clear_error();
    int rc = SSL_read_ex(s, dst, n, &done);
    if (rc != 1) return translate(s, rc);
    return done > INT_MAX ? -1 : (int32_t)done;
}

int32_t bn_tls_verify_error(uint64_t handle, uint8_t *dst, size_t n) {
    long rc = SSL_get_verify_result(connection(handle));
    if (rc == X509_V_OK) return 0;
    // AWS-LC capitalizes this message. Preserve the NATS diagnostic for DNS names.
    const char *reason = rc == X509_V_ERR_HOSTNAME_MISMATCH
        ? "hostname mismatch" : X509_verify_cert_error_string(rc);
    size_t len = strlen(reason);
    if (len > n || len > INT_MAX) return 0;
    memcpy(dst, reason, len);
    return (int32_t)len;
}

int32_t bn_tls_version(uint64_t handle, uint8_t *dst, size_t n) {
    const char *v = SSL_get_version(connection(handle));
    size_t len = strlen(v);
    if (len > n || len > INT_MAX) return 0;
    memcpy(dst, v, len);
    return (int32_t)len;
}

// The peer certificate is borrowed from the SSL object and never escapes
// the adapter. Return the digest of the DER-encoded leaf certificate.
int32_t bn_tls_details(uint64_t handle, uint8_t *cipher, size_t capacity,
                       uint8_t *fingerprint, size_t size) {
    SSL *s = connection(handle);
    const SSL_CIPHER *suite = SSL_get_current_cipher(s);
    X509 *leaf = SSL_get0_peer_certificate(s);
    if (!suite || !leaf || size < 32) return -1;
    const char *name = SSL_CIPHER_get_name(suite);
    size_t len = strlen(name);
    unsigned int bytes = 0;
    if (len > capacity || len > INT_MAX ||
        X509_digest(leaf, EVP_sha256(), fingerprint, &bytes) != 1 || bytes != 32) return -1;
    memcpy(cipher, name, len);
    return (int32_t)len;
}

void bn_tls_shutdown(uint64_t handle) {
    ERR_clear_error();
    if (SSL_is_init_finished(connection(handle))) (void)SSL_shutdown(connection(handle));
}

void bn_tls_free(uint64_t handle) {
    SSL *ssl = connection(handle);
    STACK_OF(CRYPTO_BUFFER) *denied = SSL_get_app_data(ssl);
    SSL_free(ssl);
    sk_CRYPTO_BUFFER_pop_free(denied, CRYPTO_BUFFER_free);
    ERR_clear_error();
}

