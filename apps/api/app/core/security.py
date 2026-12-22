import base64
import json
import os
from typing import Any

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import settings


def _derive_tenant_key(tenant_id: str) -> bytes:
    """Derives an isolated 256-bit AES key per tenant using HKDF-SHA256."""
    master_bytes = settings.tenant_vault_master_key.encode("utf-8")
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"henning-multi-tenant-kms-v1",
        info=f"tenant:{tenant_id}".encode("utf-8"),
    )
    return hkdf.derive(master_bytes)


def encrypt_tenant_secrets(tenant_id: str, secrets_dict: dict[str, Any]) -> str:
    """Encrypts sensitive MCP credentials bound cryptographically to tenant_id (AAD)."""
    if not secrets_dict:
        return ""
    key = _derive_tenant_key(tenant_id)
    aesgcm = AESGCM(key)
    nonce = os.urandom(12)
    aad = f"henning-aad:{tenant_id}".encode("utf-8")
    plaintext = json.dumps(secrets_dict).encode("utf-8")
    ciphertext = aesgcm.encrypt(nonce, plaintext, aad)
    return base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")


def decrypt_tenant_secrets(tenant_id: str, token: str | None) -> dict[str, Any]:
    """Decrypts MCP credentials; fails immediately if tenant_id mismatches AAD."""
    if not token:
        return {}
    raw = base64.urlsafe_b64decode(token.encode("ascii"))
    nonce, ciphertext = raw[:12], raw[12:]
    key = _derive_tenant_key(tenant_id)
    aesgcm = AESGCM(key)
    aad = f"henning-aad:{tenant_id}".encode("utf-8")
    plaintext = aesgcm.decrypt(nonce, ciphertext, aad)
    return json.loads(plaintext.decode("utf-8"))
