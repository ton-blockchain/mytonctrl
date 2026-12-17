# pyright: strict

"""On-chain commitment to the post-quantum reserve keys of a wallet (TEP-911)."""

from __future__ import annotations

import os
import struct
import subprocess
from dataclasses import dataclass

from mytoncore.utils import get_package_resource_path


SECRET_SIZE = 32 + 72
RECORD_HEAD = b"RSVK\x02"


@dataclass(frozen=True)
class PqCommitment:
    network_global_id: int
    workchain: int
    addr: str
    ml_dsa_44_hash: bytes
    slh_dsa_sha2_192s_hash: bytes

    @property
    def _root_data(self) -> bytes:
        head = RECORD_HEAD + struct.pack(">i", self.network_global_id)
        tail = struct.pack(">b", self.workchain) + bytes.fromhex(self.addr) + b"\x01" + self.ml_dsa_44_hash
        bits = int.from_bytes(head, "big") << 3 | 0b100
        bits = bits << (8 * len(tail)) | int.from_bytes(tail, "big")
        return (bits << 5 | 0b10000).to_bytes(108, "big")

    @property
    def _leaf_data(self) -> bytes:
        return b"\x02" + self.slh_dsa_sha2_192s_hash

    def to_boc(self) -> bytes:
        cells = b"\x01\xd7" + self._root_data + b"\x01" + b"\x00\x82" + self._leaf_data
        return bytes.fromhex("b5ee9c72" "01" "01" "02" "01" "00") + bytes([len(cells), 0]) + cells

    @property
    def message_body(self) -> str:
        """The body as `Message.body` holds it after the lite-client dump is parsed."""
        return ("0" + self._root_data.hex()[:-1] + self._leaf_data.hex()).upper()


def is_pq_record(message_body: str) -> bool:
    return message_body.startswith("0" + RECORD_HEAD.hex().upper())


def save_pq_secret(path: str, secret: bytes) -> None:
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
        file.write(secret)


def get_pq_public_key_hashes(secret_path: str) -> tuple[bytes, bytes]:
    """SHA-512 of the ML-DSA-44 and SLH-DSA-SHA2-192s public keys."""
    with get_package_resource_path("mytonctrl", "scripts/pq_hashes.py") as script_path:
        process = subprocess.run(
            ["uv", "run", "--no-build", "--locked", "--script", str(script_path), secret_path],
            stdout=subprocess.PIPE, text=True, timeout=300,
        )
    if process.returncode != 0:
        raise Exception(f"pq_hashes.py failed with code {process.returncode}")
    ml_dsa_44_hash, slh_dsa_sha2_192s_hash = process.stdout.split()
    return bytes.fromhex(ml_dsa_44_hash), bytes.fromhex(slh_dsa_sha2_192s_hash)
