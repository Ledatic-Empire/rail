# Public keys

The public halves of the keys that sign Ledatic's artifacts. They are kept here so that a
fingerprint shown on ledatic.org can be compared with a copy that ledatic.org does not serve.

| File | Signs | Fingerprint |
|---|---|---|
| `site_deploy.pub.pem` | every deploy manifest of ledatic.org (`/attest/site/latest.json`), Ed25519 | `7b43 91d6 4aec b9ac` |
| `fleet0.pub.pem` | release and beacon attestations, Ed25519 | `cac5 f21a 7056 4aeb` |
| `fleet0.mldsa.pub.pem` | the same witness's post-quantum key, ML-DSA-87 | `f104 a468 9b69 5115` |

A fingerprint is the first 16 hex digits of the SHA-256 of the key in DER form:

    openssl pkey -pubin -in site_deploy.pub.pem -outform DER | shasum -a 256 | cut -c1-16

The ML-DSA key needs OpenSSL 3.5 or later to parse.
