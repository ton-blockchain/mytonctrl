import hashlib
import os
import re
import stat

import pytest

from mytoncore.pq_keys import PqCommitment, get_pq_public_key_hashes, is_pq_record, save_pq_secret
from mytoncore.utils import get_package_resource_path


# TEP-911, section 5: ml_seed, slh_seed, wallet, ml_pk_sha512, slh_pk_sha512, body_hash
VECTORS = [
    (
        "fc1fdfd73ab09b643e631b6f12f417a272d2d35f2ed90e84f5ca79807b2f923d",
        "7971c95c783e7905d18fe51f0106ca50f6bdf59cd87248d471fb898b65328772f8913021d406ed7d74a9cc9d004901d7bd637cf1dc5e501f89e993016298672413f6030142ee5486",
        "007f71dc28e7578e06bd16bbe15361dddfa56a40222dc4910261e05aa6c14bce",
        "00342a64d9a6ca60c905b85054d21fbb9aefc1739d5d30e30de438480b4aea914631789af8f8ce3406aed9b9f50a0cc13d09806e267e00517058b95a99d264bc",
        "8e060ed8829e43ff0d7c3abd893fce1c5bac36f36ea473a4ef4932955203339f891d8d6e23791bc660cbb7b11f7cfde0f345654c451d7d6e4e1cc6063150b4f2",
        "14580f60e8ac59aa781df507237f422cdef57c9c3d083eaa0b1bfa31d65fbf6e",
    ),
    (
        "878557e903aa7a036c87f4e711c82c01d6ed01bcba19614756756e30c14a8e0e",
        "737f7c17728b93f2ef656f93a02b0dadc12bc93cedc41a5f07f89a720405e5a7f287009bed2207cb62a660f7b90bd14f46ee86285b44bf222949bd8b9b9ab4eb93d4db7d37089e49",
        "47caefa86550c7458435fab2a51aaa47cb9c80a9a9cf062ac440d30d3a67c72e",
        "10ca18156b16ab075748d5c04c8300adb310a5b45a0eae89e8130f9b6b0f5587e7f0a21b7030d1778acd9005681f33c6917ce5c900d3324a6551fd38557d92fd",
        "1985754105a0edeb39db987d14555c827ba6b5d0a6fc610efb82d4791b55582a400bdbb6291f75ac5dae155500593aad688ea7200197212a0157f733d8c8a608",
        "e2182ab64636d6663b97883ea52934e91717aa9a6b5e4b0173ed373d872e738d",
    ),
]


def boc_root_hash(boc: bytes) -> str:
    header, cells = boc[:11], boc[11:]
    assert header == bytes.fromhex("b5ee9c72" "0101" "02" "01" "00") + bytes([len(cells), 0])
    root, leaf = cells[:111], cells[111:]
    assert root[:2] == bytes([1, 215]) and root[110] == 1
    assert leaf[:2] == bytes([0, 130]) and len(leaf) == 67
    return hashlib.sha256(root[:110] + bytes(2) + hashlib.sha256(leaf).digest()).hexdigest()


@pytest.mark.parametrize("ml_seed, slh_seed, addr, ml_hash, slh_hash, body_hash", VECTORS)
def test_tep_911_body(ml_seed, slh_seed, addr, ml_hash, slh_hash, body_hash):
    commitment = PqCommitment(-239, 0, addr, bytes.fromhex(ml_hash), bytes.fromhex(slh_hash))
    assert boc_root_hash(commitment.to_boc()) == body_hash


@pytest.mark.skipif(not os.getenv("TEST_PQ_KEYS_UV"), reason="set TEST_PQ_KEYS_UV to run pq_hashes.py with a real uv")
@pytest.mark.parametrize("ml_seed, slh_seed, addr, ml_hash, slh_hash, body_hash", VECTORS)
def test_tep_911_public_keys(tmp_path, ml_seed, slh_seed, addr, ml_hash, slh_hash, body_hash):
    secret_path = tmp_path / "wallet.pq"
    secret_path.write_bytes(bytes.fromhex(ml_seed + slh_seed))
    assert [item.hex() for item in get_pq_public_key_hashes(str(secret_path))] == [ml_hash, slh_hash]


@pytest.mark.skipif(not os.getenv("TEST_PQ_KEYS_UV"), reason="set TEST_PQ_KEYS_UV to run pq_hashes.py with a real uv")
@pytest.mark.parametrize("size", [0, 64, 103, 105])
def test_seed_file_size_is_checked(tmp_path, size):
    secret_path = tmp_path / "wallet.pq"
    secret_path.write_bytes(bytes(size))
    with pytest.raises(Exception, match="pq_hashes.py failed with code 1"):
        get_pq_public_key_hashes(str(secret_path))


def test_save_pq_secret_writes_a_private_file(tmp_path):
    path = tmp_path / "wallet.pq"
    save_pq_secret(str(path), b"\x07" * 104)
    assert path.read_bytes() == b"\x07" * 104
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_save_pq_secret_keeps_an_existing_file(tmp_path):
    path = tmp_path / "wallet.pq"
    path.write_bytes(b"\x01" * 104)
    with pytest.raises(FileExistsError):
        save_pq_secret(str(path), b"\x02" * 104)
    assert path.read_bytes() == b"\x01" * 104


def test_lock_file_pins_the_script_dependency():
    with get_package_resource_path("mytonctrl", "scripts/pq_hashes.py") as script_path:
        script = script_path.read_text()
        lock = script_path.with_name("pq_hashes.py.lock").read_text()
    version = re.search(r'dependencies = \["pycryptodome==([0-9.]+)"\]', script).group(1)
    assert f'name = "pycryptodome"\nversion = "{version}"\n' in lock
    for platform in ("x86_64", "aarch64"):
        assert re.search(rf'abi3-manylinux2014_{platform}\S+\.whl", hash = "sha256:[0-9a-f]{{64}}"', lock)


def test_message_body_matches_the_lite_client_dump():
    # a mainnet record: lasttransdump of the wallet prints its body as these two cells
    root = "5253564B02FFFFFF118011EEAA261E54E5EC209CEF90C7212E3E766742D932B0BEB1CB4761122BB090AAA035EECC87B3C07E251D23D9F875C899BE05976F5D1F1CA2CC9B865482174CDA08EEACA683071CEAFD4F64F957C658504DFD6368C4B5BD821CDD318A638BA6A819D"
    leaf = "02C058873B62E7EA72065987835D2D61A6568065AA1898FEE2DFAA03A4F30C91F3F0E4EBC7743BA60E051049AD9FE246A637D955DD2319C20637A69F464A6C8D3F"
    commitment = PqCommitment(
        network_global_id=-239,
        workchain=0,
        addr="8f755130f2a72f6104e77c86390971f3b33a16c99585f58e5a3b08915d848555",
        ml_dsa_44_hash=ml_hash_from_root(root),
        slh_dsa_sha2_192s_hash=bytes.fromhex(leaf[2:]),
    )
    assert commitment.message_body == "0" + root + leaf
    assert is_pq_record("0" + root + leaf)


@pytest.mark.parametrize("workchain, network_global_id", [(-1, -239), (0, -3)])
def test_any_commitment_is_recognized_as_a_record(workchain, network_global_id):
    commitment = PqCommitment(network_global_id, workchain, "ab" * 32, b"\x11" * 64, b"\x22" * 64)
    assert is_pq_record(commitment.message_body)


@pytest.mark.parametrize("body", ["", "00000000", "5253564B02", "05253564B03" + "00" * 168, "0" + "AB" * 172 + "C"])
def test_other_bodies_are_not_records(body):
    assert not is_pq_record(body)


def ml_hash_from_root(root: str) -> bytes:
    bits = int(root, 16) >> 1
    return (bits & ((1 << 512) - 1)).to_bytes(64, "big")


@pytest.mark.parametrize("workchain, network_global_id", [(-1, -239), (0, -3)])
def test_workchain_and_network_are_encoded(workchain, network_global_id):
    commitment = PqCommitment(network_global_id, workchain, "ab" * 32, b"\x00" * 64, b"\xff" * 64)
    bits = int.from_bytes(commitment.to_boc()[13:121], "big") >> 5
    assert bits >> 827 == 0x5253564B
    assert bits >> 819 & 0xFF == 2
    assert bits >> 787 & 0xFFFFFFFF == network_global_id & 0xFFFFFFFF
    assert bits >> 784 & 7 == 0b100
    assert bits >> 776 & 0xFF == workchain & 0xFF
    assert bits >> 520 & ((1 << 256) - 1) == int("ab" * 32, 16)
    assert bits >> 512 & 0xFF == 1
    assert bits & ((1 << 512) - 1) == 0
