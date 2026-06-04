import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from threads_core.config import get_settings


def _derive_fernet_key(raw: str) -> bytes:
    digest = hashlib.sha256(raw.encode()).digest()
    return base64.urlsafe_b64encode(digest)


class TokenCipher:
    def __init__(self, key: str | None = None) -> None:
        settings = get_settings()
        raw = key or settings.encryption_key
        self._fernet = Fernet(_derive_fernet_key(raw))

    def encrypt(self, value: str) -> str:
        return self._fernet.encrypt(value.encode()).decode()

    def decrypt(self, value: str) -> str:
        try:
            return self._fernet.decrypt(value.encode()).decode()
        except InvalidToken as exc:
            raise ValueError("Failed to decrypt token") from exc


def get_cipher() -> TokenCipher:
    return TokenCipher()
