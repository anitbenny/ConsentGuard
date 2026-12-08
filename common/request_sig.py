import secrets
import time
from urllib.parse import urlencode

from cryptography.exceptions import InvalidSignature
from common.crypto_utils import b64u, b64u_dec, canon, pub_from_b64, sha256_hex


def request_message(method, path, query, body, token, nonce, ts):
    return canon({"m": method.upper(), "p": path, "q": urlencode(sorted(query.items())),
                  "b": sha256_hex(body), "t": sha256_hex(token.encode()), "n": nonce, "ts": ts})


def signed_headers(key, method, path, query, body, token):
    nonce, ts = secrets.token_hex(12), int(time.time())
    msg = request_message(method, path, query, body, token, nonce, ts)
    return {"Authorization": f"Bearer {token}", "X-Nonce": nonce, "X-Ts": str(ts),
            "X-Body-Hash": sha256_hex(body), "X-Req-Sig": b64u(key.sign(msg))}


def verify_request_sig(holder_pub, method, path, query, body, token, nonce, ts, sig):
    try:
        msg = request_message(method, path, query, body, token, nonce, int(ts))
        pub_from_b64(holder_pub).verify(b64u_dec(sig), msg)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False
