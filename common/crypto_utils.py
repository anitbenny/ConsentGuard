import base64
import hashlib
import json
import os
import re
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


def b64u(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def b64u_dec(value: str) -> bytes:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]*", value):
        raise ValueError("invalid_base64url")
    decoded = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
    if b64u(decoded) != value:
        raise ValueError("noncanonical_base64url")
    return decoded


def canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def sha256_hex(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def jws_sign(payload, sk, kid="cs-key-1"):
    msg = f'{b64u(canon({"alg": "EdDSA", "typ": "JWT", "kid": kid}))}.{b64u(canon(payload))}'
    return f"{msg}.{b64u(sk.sign(msg.encode()))}"


def jws_verify(token, trusted_keys, expected_iss="cg-consent-service"):
    if not isinstance(token, str) or len(token) > 16384:
        raise ValueError("bad_token")
    h, p, s = token.split(".")
    header = json.loads(b64u_dec(h))
    if not isinstance(header, dict) or set(header) != {"alg", "typ", "kid"} or header["alg"] != "EdDSA" or header["typ"] != "JWT":
        raise ValueError("bad_header")
    key = trusted_keys.get(header["kid"])
    if key is None:
        raise ValueError("unknown_kid")
    key.verify(b64u_dec(s), f"{h}.{p}".encode())
    claims = json.loads(b64u_dec(p))
    if not isinstance(claims, dict) or claims.get("iss") != expected_iss:
        raise ValueError("bad_iss")
    if any(type(claims.get(k)) is not int for k in ("nbf", "exp")):
        raise ValueError("bad_claims")
    return claims


def load_or_create_sk(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        value = Ed25519PrivateKey.generate().private_bytes_raw()
        try:
            with path.open("xb") as stream:
                stream.write(value)
            os.chmod(path, 0o600)
        except FileExistsError:
            pass
    return Ed25519PrivateKey.from_private_bytes(path.read_bytes())


def pub_b64(sk):
    return b64u(sk.public_key().public_bytes_raw())


def pub_from_b64(value):
    return Ed25519PublicKey.from_public_bytes(b64u_dec(value))
