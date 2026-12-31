// Only the Ed25519 operation crosses the FFI boundary. No exported private
// key, file access, JWT handling or authentication policy lives here.
#include <stdint.h>
#include <openssl/err.h>
#include <openssl/evp.h>

#if !defined(OPENSSL_IS_AWSLC) || !defined(BORINGSSL_PREFIX)
#error "NKey signing requires the prefixed AWS-LC archive in lib/package.blood"
#endif

int32_t bn_sign_user(const uint8_t *seed, size_t seed_len,
                     const uint8_t *nonce, size_t nonce_len,
                     uint8_t *pub, size_t pub_len,
                     uint8_t *sig, size_t sig_len) {
    if (seed_len != 32 || !nonce_len || pub_len != 32 || sig_len != 64)
        return 0;
    ERR_clear_error();
    EVP_PKEY *key = EVP_PKEY_new_raw_private_key(EVP_PKEY_ED25519, NULL,
                                                 seed, seed_len);
    EVP_MD_CTX *md = EVP_MD_CTX_new();
    int ok = key && md
        && EVP_PKEY_get_raw_public_key(key, pub, &pub_len) == 1 && pub_len == 32
        && EVP_DigestSignInit(md, NULL, NULL, NULL, key) == 1
        && EVP_DigestSign(md, sig, &sig_len, nonce, nonce_len) == 1 && sig_len == 64;
    EVP_MD_CTX_free(md);
    EVP_PKEY_free(key);
    ERR_clear_error();
    return ok;
}
