from config import PURPOSES
from common.crypto_utils import sha256_hex


def seed_notices(connection):
    for purpose, (aud, fields) in PURPOSES.items():
        for version in (1, 2, 3):
            text = f"Synthetic shop notice v{version}: allow {aud} to use {', '.join(fields)} for {purpose}. You may withdraw this consent independently."
            connection.execute("INSERT OR IGNORE INTO notices VALUES (?,?,?,?)",
                               (purpose, version, text, sha256_hex(text.encode())))
