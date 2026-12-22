"""Encryption. Everybody can lock (public key), only the owner of the password can open."""
import base64, hashlib, hmac, os, zlib
from nacl import bindings
from nacl.exceptions import CryptoError
from nacl.public import PrivateKey, PublicKey, SealedBox


class Locked(Exception):
    """Cannot be opened: wrong password or damaged file."""


class Vault:
    def __init__(self, public, private=None, page=None):
        self.public, self.private, self.page = public, private, page

    @classmethod
    def from_password(cls, password):
        password = (password or "").strip()
        if len(password) < 32:                                   # the encrypted files are public: a short password could be guessed
            raise Locked("RADAR_KEY is missing or shorter than 32 characters")
        seed = hashlib.scrypt(password.encode(), salt=b"job-radar/v1", n=2 ** 17, r=8, p=1, maxmem=2 ** 28, dklen=32)
        private = PrivateKey(seed)
        page = hashlib.pbkdf2_hmac("sha256", password.encode(), b"job-radar/page/v1", 600_000)      # docs/app.js makes the same key
        return cls(private.public_key, private, page)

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

    def page_seal(self, data, block=2048):
        """For the website, because browsers know only AES: nonce, then AES-256-GCM of (length, zlib data, zeros up to a full block)."""
        small, nonce = zlib.compress(data, 9), os.urandom(12)
        plain = len(small).to_bytes(4, "big") + small
        return nonce + bindings.crypto_aead_aes256gcm_encrypt(plain + bytes(-len(plain) % block), None, nonce, self.page)

    def page_open(self, data):
        try:
            plain = bindings.crypto_aead_aes256gcm_decrypt(data[12:], None, data[:12], self.page)
            return zlib.decompress(plain[4:4 + int.from_bytes(plain[:4], "big")])
        except (CryptoError, zlib.error, ValueError, TypeError):
            raise Locked("cannot be opened with this RADAR_KEY") from None

    def code(self, name):
        """A file name that tells nothing about its content."""
        return hmac.new(bytes(self.private), name.encode(), "sha256").hexdigest()[:32]
