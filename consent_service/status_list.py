import gzip
import io
import time
from common.crypto_utils import b64u, b64u_dec, canon, sha256_hex

LIST_SIZE = 131072
LIST_ID = "cg-revocation-1"
ISSUER = "cg-consent-service"


def check_index(index):
    if type(index) is not int or not 0 <= index < LIST_SIZE:
        raise ValueError("status_index")


class StatusList:
    def __init__(self):
        self.bits, self.version = bytearray(LIST_SIZE // 8), 0

    @classmethod
    def from_bytes(cls, bits, version):
        if len(bits) != LIST_SIZE // 8 or type(version) is not int or version < 0:
            raise ValueError("bad_status")
        result = cls()
        result.bits, result.version = bytearray(bits), version
        return result

    def snapshot(self):
        return bytes(self.bits), self.version

    def revoke(self, index):
        check_index(index)
        self.bits[index // 8] |= 1 << (7 - index % 8)
        self.version += 1

    @staticmethod
    def is_revoked(bits, index):
        check_index(index)
        return bool(bits[index // 8] & (1 << (7 - index % 8)))

    def publish(self, key):
        body = {"list_id": LIST_ID, "issuer": ISSUER, "status_purpose": "revocation",
                "version": self.version, "valid_until": int(time.time()) + 60,
                "encodedList": b64u(gzip.compress(bytes(self.bits), mtime=0))}
        return {"body": body, "sig": b64u(key.sign(canon(body)))}


def body_sha256(body):
    return sha256_hex(canon({k: body[k] for k in ("list_id", "version", "encodedList")}))


def decode_bits(body):
    encoded = body["encodedList"]
    if not isinstance(encoded, str) or len(encoded) > 50000:
        raise ValueError("bad_status_size")
    with gzip.GzipFile(fileobj=io.BytesIO(b64u_dec(encoded))) as stream:
        bits = stream.read(LIST_SIZE // 8 + 1)
    if len(bits) != LIST_SIZE // 8:
        raise ValueError("bad_status_size")
    return bits


def verify_status(signed, key):
    body = signed["body"]
    key.verify(b64u_dec(signed["sig"]), canon(body))
    if body["list_id"] != LIST_ID or body["issuer"] != ISSUER or body["status_purpose"] != "revocation":
        raise ValueError("bad_status_identity")
    if type(body["version"]) is not int or body["version"] < 0 or type(body["valid_until"]) is not int:
        raise ValueError("bad_status_version")
    return body
