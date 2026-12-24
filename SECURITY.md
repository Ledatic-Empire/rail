# Security

Rail ships a pure-Rail TLS 1.3 + X.509 stack (since v3.0.0). This file documents what that means for security-minded users, and how to report issues.

## Security posture (read this before deploying)

**Rail is not a drop-in OpenSSL replacement.** It's a minimal-surface TLS client built for one story: let a self-hosted language talk to real HTTPS APIs without a C dependency. The cryptographic code is straightforward, testable, and vector-validated, but it is **not**:

- **Constant-time.** The bignum, ECDSA, and RSA implementations are written for clarity, not for resistance to timing side-channels. An attacker who can measure precise execution timing of a Rail process can probably extract secret material.
- **Side-channel hardened.** No effort has been made to equalise memory access patterns, guard against cache-timing attacks, or resist power analysis.
- **Formally verified.** No soundness proof, no model-checked state machine. The TLS 1.3 handshake is validated against RFC 8448 §3 traces; that's a vector match, not a proof.
- **Audited.** There has been no third-party security review.
- **Feature-complete.** One cipher suite, one ECDHE group, three CertificateVerify signature algorithms (ECDSA P-256 with SHA-256, ECDSA P-521 with SHA-512, RSA-PSS with SHA-256). `https_get` validates the server's chain to the trust store; the paths that check the leaf only are named `*_unsafe_noverify`.

**What this means in practice:**

- Fine for calling a public HTTPS API from your own machine over your own network.
- Fine for traffic between machines you control.
- **Not** fine for handling third-party user traffic, client-certificate authentication, or anything where a sophisticated adversary can observe your process.

If you're evaluating this for any kind of production deployment, use OpenSSL / rustls / boringssl instead. Rail's HTTPS is for *Rail*: for the language itself to talk to the world. It is not a general-purpose TLS library.

## Cryptographic primitives shipped

The last column says what the suite (`./rail_native test`) holds today. The rest of the vectors were checked by the 34 standalone probes that lived in `tools/tls/` until 2026-10-21; they are at tag `archive/tier3-step5-precut-2026-10-21` and nothing runs them now.

| Primitive | Source vector | In the suite |
|---|---|---|
| SHA-256 | NIST "abc", "", NIST 56-byte dual-block edge case | yes, all three, and a streamed input |
| SHA-384 / SHA-512 | NIST "abc", "" | no direct vector; SHA-512 runs inside the Ed25519 tests |
| HMAC-SHA-256 | RFC 4231 Tests 1 / 2 / 4 | Test 2 only |
| HKDF | RFC 5869 Test Case 1 | yes |
| ChaCha20 | RFC 8439 §2.3.2 block, §2.4.2 114-byte | the §2.3.2 block |
| Poly1305 | RFC 8439 §2.5.2 | yes |
| ChaCha20-Poly1305 AEAD | RFC 8439 §2.8.2 | yes (the tag) |
| X25519 | RFC 7748 §5.2 Vectors 1 + 2 | Vector 1 only |
| Ed25519 | RFC 8032 Tests 1, 2, 3 | yes, and a tampered message refused |
| ECDSA-P256 | RFC 6979 §A.2.5 | yes, and an invalid signature refused |
| ECDSA-P384 | RFC 6979 §A.2.6 | no |
| ECDSA-P521 | none recorded | no |
| RSA-PSS-SHA256 | Self-signed round-trip via Python `cryptography` (not a published vector) | no |
| RSA-PKCS1-v1.5 | Self-signed round-trip via Python `cryptography` (not a published vector) | no |
| TLS 1.3 handshake | RFC 8448 §3 Simple 1-RTT trace, byte-exact | yes, with the certificate check off |

## Reporting a vulnerability

If you find a real security issue:

1. **Do not open a public GitHub issue.**
2. Email the maintainer at `hello@ledatic.org`. A plaintext email is fine; Rail's threat model doesn't yet include encrypted reports as a hard requirement.
3. Include a minimal reproducer. A Rail program that exhibits the bug is ideal; a test vector + expected-vs-actual output is next best.
4. Expect an acknowledgement within a few days. Fixes land on `master` and get tagged as a point release.

Non-security bugs (including crypto correctness issues that aren't exploitable) should go on the regular GitHub issue tracker.

## Scope

The TLS stack of the current release is in scope for security reports. So is the cert chain walker, the `/etc/ssl/cert.pem` loader, and the URL-parser surface in `stdlib/https_client.rail`.

Out of scope:

- Side-channel / timing issues in the bignum or elliptic-curve code: acknowledged limitation, see "Security posture" above.
- Compiler bugs that corrupt emitted code are bugs, not security issues, unless they produce a specific cryptographic failure.
- DoS via a malicious cert payload parsed by `stdlib/asn1.rail`: we handle malformed inputs with a bounded fail-path (returns 0), but have not fuzzed exhaustively.
