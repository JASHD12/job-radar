"""Encryption. Everybody can lock (public key), only the owner of the password can open."""
import base64, hashlib, hmac, zlib
from nacl.exceptions import CryptoError
from nacl.public import PrivateKey, PublicKey, SealedBox


class Locked(Exception):
    """Cannot be opened: wrong password or damaged file."""


class Vault:
    def __init__(self, public, private=None):
        self.public, self.private = public, private

    @classmethod
    def from_password(cls, password):
        password = (password or "").strip()
        if len(password) < 32:                                   # the encrypted files are public: a short password could be guessed
            raise Locked("RADAR_KEY is missing or shorter than 32 characters")
        seed = hashlib.scrypt(password.encode(), salt=b"job-radar/v1", n=2 ** 17, r=8, p=1, maxmem=2 ** 28, dklen=32)
        private = PrivateKey(seed)
        return cls(private.public_key, private)

    @classmethod
    def from_public(cls, text):
        return cls(PublicKey(base64.b64decode(text.strip())))

    def public_text(self):
        return base64.b64encode(bytes(self.public)).decode() + "\n"

    def seal(self, data):
        return SealedBox(self.public).encrypt(zlib.compress(data, 9))

    def open(self, data):
        try:
            return zlib.decompress(SealedBox(self.private).decrypt(data))
        except (CryptoError, zlib.error, ValueError, TypeError):
            raise Locked("cannot be opened with this RADAR_KEY") from None

    def code(self, name):
        """A file name that tells nothing about its content."""
        return hmac.new(bytes(self.private), name.encode(), "sha256").hexdigest()[:32]
