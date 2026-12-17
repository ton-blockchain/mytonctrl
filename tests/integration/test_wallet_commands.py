import os
import base64
import hashlib
import shlex
import shutil
import stat
import sys

from mypylib import Dict
from mytoncore.models import Account, Block, Message, Transaction
from mytoncore.mytoncore import MyTonCore
from mytoncore.pq_keys import PqCommitment
from mytoncore.utils import raw_addr_to_b64
from modules.wallet import WalletModule

from pytest_mock import MockerFixture


WALLET_ADDR = raw_addr_to_b64("-1:" + "3" * 64)
WALLET_ADDR_2 = raw_addr_to_b64("0:" + "44" * 32)
BAD_ADDR_ERROR = "argument wallet_addr: expected a TON address (in user-friendly or raw form), got 'not_an_address'"


def test_nw(cli, ton, monkeypatch):
    created_wallet = Dict()

    def fake_create_wallet(self, wallet_name, workchain, version):
        nonlocal created_wallet
        wallet = Dict()
        wallet.name = wallet_name
        wallet.workchain = workchain
        wallet.version = version
        wallet.addrB64 = "test"
        wallet.addrB64_init = "test_init"
        created_wallet = wallet
        return wallet

    monkeypatch.setattr(WalletModule, "create_wallet", fake_create_wallet)

    # happy path
    output = cli.execute("nw", no_color=True)

    assert created_wallet is not None
    assert created_wallet.name == "wallet_001"
    assert created_wallet.workchain == 0
    assert created_wallet.addrB64 == "test"
    assert output.splitlines()[1].split() == ["wallet_001", "0", "test_init"]

    # provide workchain and wallet name
    created_wallet = Dict()
    output = cli.execute("nw -1 my_wallet", no_color=True)

    assert created_wallet.name == "my_wallet"
    assert created_wallet.workchain == -1
    assert created_wallet.version == "v1"
    assert output.splitlines()[1].split() == ["my_wallet", "-1", "test_init"]

    # provide workchain, wallet name, version
    created_wallet = Dict()
    output = cli.execute("nw 0 test_wallet v3", no_color=True)

    assert created_wallet.name == "test_wallet"
    assert created_wallet.workchain == 0
    assert created_wallet.version == "v3"
    assert output.splitlines()[1].split() == ["test_wallet", "0", "test_init"]

    # a version with a revision
    created_wallet = Dict()
    output = cli.execute("nw 0 full_wallet v3r2", no_color=True)

    assert created_wallet.name == "full_wallet"
    assert created_wallet.workchain == 0
    assert created_wallet.version == "v3r2"
    assert output.splitlines()[1].split() == ["full_wallet", "0", "test_init"]

    # Bad args
    created_wallet = Dict()
    output = cli.execute("nw 0", no_color=True)
    assert "nw: error: workchain_id and wallet_name must be given together" in output
    output = cli.execute("nw abc my_wallet", no_color=True)
    assert "usage: nw [-h] [workchain_id] [wallet_name] [version]" in output
    assert "nw: error: argument workchain_id: invalid int value: 'abc'" in output
    output = cli.execute("nw 0 my_wallet v3 1001", no_color=True)
    assert "nw: error: unrecognized arguments: 1001" in output
    output = cli.execute("nw 0 my_wallet hv1", no_color=True)
    assert "nw: error: argument version: expected a wallet version v1, v2 or v3, optionally with a revision like v3r2, got 'hv1'" in output
    assert not created_wallet


def test_aw(cli, ton, monkeypatch, mocker: MockerFixture):
    # Bad args
    output = cli.execute("aw", no_color=True)
    assert "aw: error: one of the arguments wallet_name --all is required" in output
    output = cli.execute("aw my_wallet --all", no_color=True)
    assert "aw: error: argument --all: not allowed with argument wallet_name" in output
    output = cli.execute("aw my_wallet other_wallet", no_color=True)
    assert "usage: aw [-h] [--all] [wallet_name]" in output
    assert "aw: error: unrecognized arguments: other_wallet" in output

    get_local_wallet_mock = mocker.Mock()
    activate_wallet_mock = mocker.Mock()
    wallets_check_mock = mocker.Mock()
    monkeypatch.setattr(MyTonCore, "GetLocalWallet", get_local_wallet_mock)
    monkeypatch.setattr(WalletModule, "do_activate_wallet", activate_wallet_mock)
    monkeypatch.setattr(WalletModule, '_wallets_check', wallets_check_mock)

    # happy path
    output = cli.execute("aw my_wallet", no_color=True)

    get_local_wallet_mock.assert_called_once_with("my_wallet")
    activate_wallet_mock.assert_called_once_with(get_local_wallet_mock.return_value)
    wallets_check_mock.assert_not_called()
    assert "ActivateWallet - OK" in output

    # happy path all wallets
    get_local_wallet_mock.reset_mock()
    activate_wallet_mock.reset_mock()
    wallets_check_mock.reset_mock()
    output = cli.execute("aw --all", no_color=True)

    get_local_wallet_mock.assert_not_called()
    activate_wallet_mock.assert_not_called()
    wallets_check_mock.assert_called_once()
    assert "ActivateWallet - OK" in output


def test_wl(cli, ton, monkeypatch, mocker: MockerFixture):
    get_wallets_mock = mocker.Mock()
    get_account_mock = mocker.Mock()
    monkeypatch.setattr(WalletModule, 'get_wallets', get_wallets_mock)
    monkeypatch.setattr(MyTonCore, "GetAccount", get_account_mock)

    output = cli.execute("wl extra", no_color=True)
    assert "usage: wl [-h]" in output
    assert "wl: error: unrecognized arguments: extra" in output
    get_wallets_mock.assert_not_called()

    # no wallets
    get_wallets_mock.return_value = []
    output = cli.execute("wl", no_color=True)
    assert "No data" in output
    get_account_mock.assert_not_called()

    # active wallet
    get_wallets_mock.reset_mock()
    get_account_mock.reset_mock()
    wallet1 = Dict()
    wallet1.name = "wallet1"
    wallet1.addrB64 = "wallet_1_addr"
    wallet1.addrB64_init = "wallet_1_addr_init"
    wallet1.version = "v3"
    wallet1.workchain = 0

    account1 = Dict()
    account1.status = "active"
    account1.balance = 100.5

    get_wallets_mock.return_value = [wallet1]
    get_account_mock.return_value = account1

    output = cli.execute("wl", no_color=True)
    assert output.splitlines()[1].split() == ["wallet1", "active", "100.5", "v3", "0", "wallet_1_addr"]
    get_account_mock.assert_called_once_with("wallet_1_addr")
    get_wallets_mock.assert_called_once()

    # inactive wallet
    get_wallets_mock.reset_mock()
    get_account_mock.reset_mock()
    wallet2 = Dict()
    wallet2.name = "wallet2"
    wallet2.addrB64 = "wallet_2_addr"
    wallet2.addrB64_init = "wallet_2_addr_init"
    wallet2.version = "v1"
    wallet2.workchain = -1

    account2 = Dict()
    account2.status = "uninit"
    account2.balance = 0

    get_wallets_mock.return_value = [wallet1, wallet2]
    get_account_mock.side_effect = [account1, account2]

    output = cli.execute("wl", no_color=True)

    get_account_mock.assert_has_calls(calls=[mocker.call("wallet_1_addr"), mocker.call("wallet_2_addr")], any_order=False)
    get_wallets_mock.assert_called_once()
    assert output.splitlines()[1].split() == ["wallet1", "active", "100.5", "v3", "0", "wallet_1_addr"]
    assert output.splitlines()[2].split() == ["wallet2", "uninit", "0", "v1", "-1", "wallet_2_addr_init"]



def test_iw(cli, ton, monkeypatch, tmp_path):
    wallets_dir = ton.walletsDir

    assert len(os.listdir(wallets_dir)) == 0

    # Bad args
    output = cli.execute("iw", no_color=True)
    assert "usage: iw [-h] wallet_addr wallet_secret_key [pq_secret_key]" in output
    assert "iw: error: the following arguments are required: wallet_addr, wallet_secret_key" in output
    assert len(os.listdir(wallets_dir)) == 0

    # Bad args
    output = cli.execute(f"iw {WALLET_ADDR}", no_color=True)
    assert "iw: error: the following arguments are required: wallet_secret_key" in output
    assert len(os.listdir(wallets_dir)) == 0
    output = cli.execute("iw not_an_address c2VjcmV0", no_color=True)
    assert f"iw: error: {BAD_ADDR_ERROR}" in output
    assert len(os.listdir(wallets_dir)) == 0

    # happy path
    test_addr = "EQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAM9c"
    test_key = base64.b64encode(b"\x01\x02"*16).decode()

    output = cli.execute(f"iw {test_addr} {test_key}", no_color=True)

    wallet_name = 'wallet_001'
    assert f"Wallet name: {wallet_name}" in output
    addr_file = wallets_dir + wallet_name + ".addr"
    pk_file = wallets_dir + wallet_name + ".pk"
    assert os.path.exists(addr_file)
    assert os.path.exists(pk_file)
    with open(pk_file, 'rb') as f:
        stored_pk = f.read()
        assert stored_pk == b"\x01\x02"*16
    with open(addr_file, 'rb') as f:
        stored_addr = f.read()
        assert stored_addr == b"\x00" * 32 + b"\x00" * 4  # addr + wc

    # one more wallet
    test_addr2 = "Ef8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADAU"

    output = cli.execute(f"iw {test_addr2} {test_key}", no_color=True)

    wallet_name2 = 'wallet_002'
    assert f"Wallet name: {wallet_name2}" in output
    addr_file2 = wallets_dir + wallet_name2 + ".addr"
    pk_file2 = wallets_dir + wallet_name2 + ".pk"
    assert os.path.exists(addr_file2)
    assert os.path.exists(pk_file2)
    with open(pk_file2, 'rb') as f:
        stored_pk2 = f.read()
        assert stored_pk2 == b"\x01\x02"*16
    with open(addr_file2, 'rb') as f:
        stored_addr = f.read()
        assert stored_addr == b"\x00" * 32 + b'\xff\xff\xff\xff'  # addr + wc
    wallet_files = os.listdir(wallets_dir)
    assert f"{wallet_name}.addr" in wallet_files
    assert f"{wallet_name}.pk" in wallet_files
    assert f"{wallet_name2}.addr" in wallet_files
    assert f"{wallet_name2}.pk" in wallet_files
    assert not [name for name in wallet_files if name.endswith(".pq")]

    # with the post-quantum secret key
    for bad_pq_key in (base64.b64encode(bytes(103)).decode(), test_key, "not_base64"):
        output = cli.execute(f"iw {test_addr} {test_key} {bad_pq_key}", no_color=True)
        assert "iw: error: argument pq_secret_key: expected a post-quantum secret key as ew prints it (104 bytes in base64)" in output
    assert sorted(os.listdir(wallets_dir)) == sorted(wallet_files)

    pq_secret = bytes(range(104))
    output = cli.execute(f"iw {test_addr} {test_key} {base64.b64encode(pq_secret).decode()}", no_color=True)
    assert "Wallet name: wallet_003" in output
    with open(wallets_dir + "wallet_003.pq", 'rb') as f:
        assert f.read() == pq_secret
    assert stat.S_IMODE(os.stat(wallets_dir + "wallet_003.pq").st_mode) == 0o600
    assert sorted(set(os.listdir(wallets_dir)) - set(wallet_files)) == ["wallet_003.addr", "wallet_003.pk", "wallet_003.pq"]


def test_swv(cli, ton, monkeypatch):
    # Bad args
    output = cli.execute("swv", no_color=True)
    assert "usage: swv [-h] wallet_addr wallet_version" in output
    assert "swv: error: the following arguments are required: wallet_addr, wallet_version" in output
    output = cli.execute(f"swv {WALLET_ADDR}", no_color=True)
    assert "swv: error: the following arguments are required: wallet_version" in output
    output = cli.execute("swv not_an_address v3", no_color=True)
    assert f"swv: error: {BAD_ADDR_ERROR}" in output
    assert "not_an_address" not in ton.GetWalletsVersionList()
    output = cli.execute(f"swv {WALLET_ADDR} v4", no_color=True)
    assert "swv: error: argument wallet_version: expected a wallet version v1, v2 or v3, optionally with a revision like v3r2, got 'v4'" in output
    assert WALLET_ADDR not in ton.GetWalletsVersionList()

    # happy path
    test_addr = WALLET_ADDR
    test_version = "v1r3"
    wallets_version_list = ton.GetWalletsVersionList()
    assert test_addr not in wallets_version_list

    output = cli.execute(f"swv {test_addr} {test_version}", no_color=True)

    assert "SetWalletVersion - OK" in output
    wallets_version_list = ton.GetWalletsVersionList()
    assert test_addr in wallets_version_list
    assert wallets_version_list[test_addr] == "v1r3"

    # update wallet version
    test_version2 = "v3"

    output = cli.execute(f"swv {test_addr} {test_version2}", no_color=True)

    assert "SetWalletVersion - OK" in output
    wallets_version_list = ton.GetWalletsVersionList()
    assert test_addr in wallets_version_list
    assert wallets_version_list[test_addr] == "v3"

    # another wallet
    test_addr2 = WALLET_ADDR_2
    test_version3 = "v2r2"

    output = cli.execute(f"swv {test_addr2} {test_version3}", no_color=True)

    assert "SetWalletVersion - OK" in output
    wallets_version_list = ton.GetWalletsVersionList()
    assert test_addr in wallets_version_list
    assert wallets_version_list[test_addr] == "v3"
    assert test_addr2 in wallets_version_list
    assert wallets_version_list[test_addr2] == "v2r2"


def create_wallet_files(base_path: str, pk: bytes, addr: bytes):
    with open(base_path + ".pk", 'wb') as f:
        f.write(pk)
    with open(base_path + ".addr", 'wb') as f:
        f.write(addr)


def test_ew(cli, ton, monkeypatch, tmp_path):
    wallets_dir = ton.walletsDir

    # Bad args
    output = cli.execute("ew", no_color=True)
    assert "usage: ew [-h] wallet_name" in output
    assert "ew: error: the following arguments are required: wallet_name" in output

    # happy path
    wallet_name = "test_wallet_001"
    wallet_addr = "Ef8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADAU"
    wallet_key_bytes = b"\x01"*32
    wallet_key_b64 = base64.b64encode(wallet_key_bytes).decode()

    ton.GetWalletsVersionList()[wallet_addr] = "v3"  # avoid going to ton.GetAccount

    wallet_path = wallets_dir + wallet_name
    create_wallet_files(wallet_path, wallet_key_bytes, b"\x00" * 32 + b'\xff\xff\xff\xff')

    output = cli.execute(f"ew {wallet_name}", no_color=True)
    assert f"Wallet name: {wallet_name}" in output
    assert f"Address: {wallet_addr}" in output
    assert f"Secret key: {wallet_key_b64}" in output
    assert "Post-quantum" not in output

    # with a post-quantum secret
    with open(wallet_path + ".pq", 'wb') as f:
        f.write(b"\x02" * 104)
    pq_key_b64 = base64.b64encode(b"\x02" * 104).decode()
    output = cli.execute(f"ew {wallet_name}", no_color=True)
    assert f"Secret key: {wallet_key_b64}" in output
    assert f"Post-quantum secret key: {pq_key_b64}" in output


def test_dw(cli, ton, monkeypatch, mocker: MockerFixture):
    # Bad args
    output = cli.execute("dw", no_color=True)
    assert "usage: dw [-h] wallet_name" in output
    assert "dw: error: the following arguments are required: wallet_name" in output

    # cancel deletion
    monkeypatch.setattr('builtins.input', lambda _: 'no')
    output = cli.execute("dw test_wallet", no_color=True)
    assert "Cancel wallet deletion" in output

    # happy path
    wallet_name = 'test_wallet'
    wallet_path = ton.walletsDir + wallet_name
    create_wallet_files(wallet_path, b'\x01' * 32, b"\x00" * 32 + b'\xff\xff\xff\xff')
    wallet_addr = "Ef8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADAU"
    ton.GetWalletsVersionList()[wallet_addr] = "v3"  # avoid going to ton.GetAccount
    assert os.path.exists(wallet_path + '.addr')
    assert os.path.exists(wallet_path + '.pk')
    monkeypatch.setattr('builtins.input', lambda _: 'yes')
    output = cli.execute("dw test_wallet", no_color=True)
    assert "DeleteWallet - OK" in output
    assert not os.path.exists(wallet_path + '.addr')
    assert not os.path.exists(wallet_path + '.pk')

    # the post-quantum secret is deleted with the wallet
    create_wallet_files(wallet_path, b'\x01' * 32, b"\x00" * 32 + b'\xff\xff\xff\xff')
    open(wallet_path + '.pq', 'wb').close()
    output = cli.execute("dw test_wallet", no_color=True)
    assert "DeleteWallet - OK" in output
    assert not os.path.exists(wallet_path + '.pk')
    assert not os.path.exists(wallet_path + '.pq')


FAKE_UV = '''import hashlib, os, sys
assert sys.argv[1:5] == ["run", "--no-build", "--locked", "--script"], sys.argv
assert os.path.isfile(sys.argv[5]) and os.path.isfile(sys.argv[5] + ".lock"), sys.argv
seeds = open(sys.argv[6], "rb").read()
print(hashlib.sha512(seeds[:32]).hexdigest())
print(hashlib.sha512(seeds[32:]).hexdigest())
'''


class PqKeysNetwork:
    """A validator wallet whose sends land in the account history."""

    ADDR = "ab" * 32

    def __init__(self, ton, monkeypatch):
        self.path = ton.walletsDir + "validator_wallet_001"
        self.addr_b64 = raw_addr_to_b64(f"-1:{self.ADDR}")
        create_wallet_files(self.path, b"\x01" * 32, bytes.fromhex(self.ADDR) + b"\xff\xff\xff\xff")
        ton.GetWalletsVersionList()[self.addr_b64] = "v1"
        self.uv = os.path.join(ton.local.my_temp_dir, "bin", "uv")
        os.makedirs(os.path.dirname(self.uv))
        monkeypatch.setenv("PATH", os.path.dirname(self.uv) + os.pathsep + os.environ["PATH"])
        self.install_uv(f"exec {shlex.quote(sys.executable)} -c {shlex.quote(FAKE_UV)} \"$@\"")
        self.account = Account(-1, self.ADDR, status="active", balance=10)
        self.global_id = -239
        self.history = []
        self.sent = []
        self.deliver = True
        monkeypatch.setattr(MyTonCore, "GetAccount", lambda _, addr: self.account)
        monkeypatch.setattr(MyTonCore, "GetAccountHistory", lambda _, account, limit: self.history)
        monkeypatch.setattr(ton.liteClient, "run", self.lite_client)
        monkeypatch.setattr(WalletModule, "do_move_coins", lambda *args, **kwargs: self.do_move_coins(*args, **kwargs))

    def install_uv(self, script: str):
        with open(self.uv, 'w') as f:
            f.write("#!/bin/sh\n" + script + "\n")
        os.chmod(self.uv, 0o755)

    @property
    def secret(self) -> bytes:
        with open(self.path + ".pq", 'rb') as f:
            return f.read()

    def commitment(self, secret: bytes) -> PqCommitment:
        ml_dsa_hash, slh_dsa_hash = hashlib.sha512(secret[:32]).digest(), hashlib.sha512(secret[32:]).digest()
        return PqCommitment(self.global_id, -1, self.ADDR, ml_dsa_hash, slh_dsa_hash)

    @property
    def body(self) -> str:
        return self.commitment(self.secret).message_body

    def lite_client(self, cmd):
        assert cmd == "getconfig 19"
        return f"ConfigParam(19) = ( global_id:{self.global_id})\nx{{FFFFFF11}}\n"

    def add_message(self, body: str, dest_addr: str = ADDR, src_addr: str = ADDR):
        transaction = Transaction(Block(-1, "8000000000000000", 1, "", ""), "ord", 0, 0)
        self.history.append(Message(transaction, -1, -1, src_addr, dest_addr, 0.001, body))

    def do_move_coins(self, _, wallet, dest, coins, flags):
        with open(flags[flags.index("-B") + 1], 'rb') as f:
            self.sent.append((wallet.name, dest, coins, flags[:-1], f.read()))
        if self.deliver:
            self.add_message(self.body)


def test_create_pq_keys(cli, ton, monkeypatch):
    network = PqKeysNetwork(ton, monkeypatch)
    prompts = []
    monkeypatch.setattr('builtins.input', lambda text: prompts.append(text) or "yes")
    output = cli.execute("create_pq_keys validator_wallet_001", no_color=True)

    assert len(prompts) == 1
    assert f"Post-quantum secret key file: {network.path}.pq" in output
    assert "Back it up" in output
    row = next(line for line in output.splitlines() if line.startswith("validator_wallet_001"))
    assert row.split() == ["validator_wallet_001", network.addr_b64, "mainnet", "(-239)", "0.001"]
    assert "CreatePqKeys - OK" in output

    assert len(network.secret) == 104
    assert b"\x01" * 32 not in network.secret
    assert stat.S_IMODE(os.stat(network.path + ".pq").st_mode) == 0o600
    assert base64.b64encode(network.secret).decode() not in output
    commitment = network.commitment(network.secret)
    assert network.sent == [("validator_wallet_001", network.addr_b64, 0.001, ["-n", "-B"], commitment.to_boc())]

    # the second run keeps the secret and sends nothing
    secret = network.secret
    output = cli.execute("create_pq_keys validator_wallet_001", no_color=True)
    assert "CreatePqKeys error: the key hashes of validator_wallet_001 are already published, nothing was sent" in output
    assert "CreatePqKeys - OK" not in output
    assert network.secret == secret
    assert len(network.sent) == 1
    assert len(prompts) == 1


def test_create_pq_keys_validator_wallet_by_default(cli, ton, monkeypatch):
    network = PqKeysNetwork(ton, monkeypatch)
    monkeypatch.setitem(ton.local.db, "validatorWalletName", None)
    output = cli.execute("create_pq_keys -y", no_color=True)
    assert "Validator wallet not configured" in output
    assert not os.path.exists(network.path + ".pq")
    assert network.sent == []

    create_wallet_files(ton.walletsDir + "other", b"\x02" * 32, b"\xcd" * 32 + b"\xff\xff\xff\xff")
    ton.local.db["validatorWalletName"] = "validator_wallet_001"
    output = cli.execute("create_pq_keys -y", no_color=True)
    assert "CreatePqKeys - OK" in output
    assert [(name, dest) for name, dest, *_ in network.sent] == [("validator_wallet_001", network.addr_b64)]
    assert not os.path.exists(ton.walletsDir + "other.pq")


def test_create_pq_keys_confirmation(cli, ton, monkeypatch):
    network = PqKeysNetwork(ton, monkeypatch)
    for answer in ("no", "y", ""):
        monkeypatch.setattr('builtins.input', lambda _, answer=answer: answer)
        output = cli.execute("create_pq_keys validator_wallet_001", no_color=True)
        assert "Cancel publication of the post-quantum keys" in output
        assert "CreatePqKeys - OK" not in output
    assert network.sent == []
    secret = network.secret

    def no_input(_):
        raise AssertionError("must not ask")

    monkeypatch.setattr('builtins.input', no_input)
    output = cli.execute("create_pq_keys validator_wallet_001 -y", no_color=True)
    assert "CreatePqKeys - OK" in output
    assert network.secret == secret
    assert len(network.sent) == 1


def test_create_pq_keys_not_published(cli, ton, monkeypatch):
    network = PqKeysNetwork(ton, monkeypatch)
    network.deliver = False
    output = cli.execute("create_pq_keys validator_wallet_001 -y", no_color=True)
    assert "CreatePqKeys error: the message is not found in the account history" in output
    assert "CreatePqKeys - OK" not in output

    # a retry sends the same record, a late first message is enough as well
    first_body = network.sent[0][4]
    cli.execute("create_pq_keys validator_wallet_001 -y", no_color=True)
    assert [item[4] for item in network.sent] == [first_body, first_body]
    network.add_message(network.body)
    output = cli.execute("create_pq_keys validator_wallet_001 -y", no_color=True)
    assert "already published" in output
    assert len(network.sent) == 2


def test_create_pq_keys_ignores_other_messages(cli, ton, monkeypatch):
    network = PqKeysNetwork(ton, monkeypatch)
    monkeypatch.setattr('builtins.input', lambda _: "no")
    cli.execute("create_pq_keys validator_wallet_001", no_color=True)
    other = network.commitment(b"\x05" * 104)
    network.add_message(other.message_body, src_addr="cd" * 32)
    network.add_message(network.body, dest_addr="cd" * 32)
    network.add_message("0" + "AB" * 172 + "C")
    network.add_message(None)
    prompts = []
    monkeypatch.setattr('builtins.input', lambda text: prompts.append(text) or "no")
    output = cli.execute("create_pq_keys validator_wallet_001", no_color=True)
    assert "already published" not in output
    assert prompts == ["Publish the key hashes with a message from the wallet to itself (yes/no): "]
    assert "Cancel publication" in output


def test_create_pq_keys_asks_when_other_keys_are_published(cli, ton, monkeypatch):
    network = PqKeysNetwork(ton, monkeypatch)
    network.add_message(network.commitment(b"\x05" * 104).message_body)
    prompts = []
    answers = iter(["no", "yes", "no", "yes", "yes"])
    monkeypatch.setattr('builtins.input', lambda text: prompts.append(text) or next(answers))

    # the secret file is missing: nothing is created without a confirmation, -y does not skip it
    output = cli.execute("create_pq_keys validator_wallet_001 -y", no_color=True)
    assert f"Other key hashes are already published for validator_wallet_001, {network.path}.pq does not exist" in output
    assert "Cancel publication of the post-quantum keys" in output
    assert not os.path.exists(network.path + ".pq")
    assert network.sent == []

    # confirmed, then declined at the usual question: the new secret stays, nothing is sent
    output = cli.execute("create_pq_keys validator_wallet_001", no_color=True)
    assert "Cancel publication of the post-quantum keys" in output
    secret = network.secret
    assert network.sent == []

    # the secret file does not match the published record
    output = cli.execute("create_pq_keys validator_wallet_001 -y", no_color=True)
    assert f"Other key hashes are already published for validator_wallet_001, {network.path}.pq does not match them" in output
    assert "CreatePqKeys - OK" in output
    assert network.secret == secret
    assert [item[4] for item in network.sent] == [network.commitment(secret).to_boc()]
    assert prompts == [
        "Publish one more record (yes/no): ",
        "Publish one more record (yes/no): ",
        "Publish the key hashes with a message from the wallet to itself (yes/no): ",
        "Publish one more record (yes/no): ",
    ]

    # both records are in the history now, the local keys are among them
    output = cli.execute("create_pq_keys validator_wallet_001 -y", no_color=True)
    assert "CreatePqKeys error: the key hashes of validator_wallet_001 are already published, nothing was sent" in output
    assert len(network.sent) == 1
    assert len(prompts) == 4


def test_create_pq_keys_uv_not_installed_decline(cli, ton, monkeypatch):
    network = PqKeysNetwork(ton, monkeypatch)
    prompts = []
    monkeypatch.setattr(shutil, "which", lambda name: None)
    monkeypatch.setattr('builtins.input', lambda text: prompts.append(text) or "n")
    output = cli.execute("create_pq_keys validator_wallet_001 -y", no_color=True)
    assert prompts == ["uv is not installed. Install it? [y/n] "]
    assert "CreatePqKeys - OK" not in output
    assert not os.path.exists(network.path + ".pq")
    assert network.sent == []


def test_create_pq_keys_uv_failure(cli, ton, monkeypatch):
    network = PqKeysNetwork(ton, monkeypatch)
    network.install_uv("echo 'no network' >&2; exit 2")
    output = cli.execute("create_pq_keys validator_wallet_001 -y", no_color=True)
    assert "pq_hashes.py failed with code 2" in output
    assert network.sent == []
    secret = network.secret

    # the next run uses the same secret
    network.install_uv(f"exec {shlex.quote(sys.executable)} -c {shlex.quote(FAKE_UV)} \"$@\"")
    output = cli.execute("create_pq_keys validator_wallet_001 -y", no_color=True)
    assert "CreatePqKeys - OK" in output
    assert network.secret == secret


def test_create_pq_keys_recognizes_the_keys_after_export_and_import(cli, ton, monkeypatch):
    network = PqKeysNetwork(ton, monkeypatch)
    monkeypatch.setattr('builtins.input', lambda _: "yes")
    cli.execute("create_pq_keys validator_wallet_001", no_color=True)
    secret = network.secret

    exported = dict(line.split(": ", 1) for line in cli.execute("ew validator_wallet_001", no_color=True).splitlines() if ": " in line)
    cli.execute("dw validator_wallet_001", no_color=True)
    assert not os.path.exists(network.path + ".pq")
    output = cli.execute(f"iw {exported['Address']} {exported['Secret key']} {exported['Post-quantum secret key']}", no_color=True)
    assert "Wallet name: wallet_001" in output
    with open(ton.walletsDir + "wallet_001.pq", 'rb') as f:
        assert f.read() == secret

    output = cli.execute("create_pq_keys wallet_001 -y", no_color=True)
    assert "CreatePqKeys error: the key hashes of wallet_001 are already published, nothing was sent" in output
    assert len(network.sent) == 1


def test_create_pq_keys_inactive_wallet(cli, ton, monkeypatch):
    network = PqKeysNetwork(ton, monkeypatch)
    network.account = Account(-1, network.ADDR, status="uninit")
    output = cli.execute("create_pq_keys validator_wallet_001 -y", no_color=True)
    assert "account is uninitialized" in output
    assert not os.path.exists(network.path + ".pq")
    assert network.sent == []


def test_mg(cli, ton, monkeypatch, mocker: MockerFixture):
    get_local_wallet_mock = mocker.Mock()
    get_destination_addr_mock = mocker.Mock(return_value="dest_addr_parsed")
    move_coins_mock = mocker.Mock()
    monkeypatch.setattr(MyTonCore, "GetLocalWallet", get_local_wallet_mock)
    monkeypatch.setattr(MyTonCore, "get_destination_addr", get_destination_addr_mock)
    monkeypatch.setattr(WalletModule, "do_move_coins", move_coins_mock)

    # Bad args
    output = cli.execute("mg", no_color=True)
    assert "usage: mg [-h] [-n] [-b] [-C COMMENT] [-t TIMEOUT] [-m MODE] [-B BODY]" in output
    assert "mg: error: the following arguments are required: wallet_name, destination, amount" in output
    output = cli.execute("mg wallet1", no_color=True)
    assert "mg: error: the following arguments are required: destination, amount" in output
    output = cli.execute("mg wallet1 dest_addr", no_color=True)
    assert "mg: error: the following arguments are required: amount" in output
    output = cli.execute("mg wallet1 dest_addr abc", no_color=True)
    assert "mg: error: argument amount: expected an amount in TON or all / alld, got 'abc'" in output
    output = cli.execute("mg wallet1 dest_addr -5", no_color=True)
    assert "mg: error: argument amount: amount must be a non-negative number, got -5" in output
    output = cli.execute("mg wallet1 dest_addr 10 -Some flags", no_color=True)
    assert "mg: error: unrecognized arguments: -Some flags" in output
    output = cli.execute("mg wallet1 dest_addr 10 -x 1", no_color=True)
    assert "mg: error: unrecognized arguments: -x 1" in output
    output = cli.execute("mg wallet1 dest_addr 10 extra", no_color=True)
    assert "mg: error: unrecognized arguments: extra" in output
    get_local_wallet_mock.assert_not_called()
    get_destination_addr_mock.assert_not_called()
    move_coins_mock.assert_not_called()

    # happy path
    output = cli.execute("mg wallet1 dest_addr 10", no_color=True)
    assert "MoveCoins - OK" in output
    get_local_wallet_mock.assert_called_once_with("wallet1")
    get_destination_addr_mock.assert_called_once_with("dest_addr")
    move_coins_mock.assert_called_once_with(
        get_local_wallet_mock.return_value,
        "dest_addr_parsed",
        10.0,
        flags=[]
    )

    # with flags
    for reset in (get_local_wallet_mock, get_destination_addr_mock, move_coins_mock):
        reset.reset_mock()
    output = cli.execute("mg wallet2 dest_addr_2 all -n --comment hello -m 1 -t 120", no_color=True)
    assert "MoveCoins - OK" in output
    get_local_wallet_mock.assert_called_once_with("wallet2")
    get_destination_addr_mock.assert_called_once_with("dest_addr_2")
    move_coins_mock.assert_called_once_with(
        get_local_wallet_mock.return_value,
        "dest_addr_parsed",
        "all",
        flags=["-n", "-C", "hello", "-t", "120", "-m", "1"]
    )

    move_coins_mock.reset_mock()
    output = cli.execute("mg -b -B body.boc -I init.boc wallet2 dest_addr_2 1.5", no_color=True)
    assert "MoveCoins - OK" in output
    move_coins_mock.assert_called_once_with(
        get_local_wallet_mock.return_value,
        "dest_addr_parsed",
        1.5,
        flags=["-b", "-B", "body.boc", "-I", "init.boc"]
    )


def test_mgtp(cli, ton, monkeypatch, mocker: MockerFixture):
    get_local_wallet_mock = mocker.Mock()
    get_destination_addr_mock = mocker.Mock(return_value="dest_addr_parsed")
    do_move_coins_through_proxy_mock = mocker.Mock()
    monkeypatch.setattr(MyTonCore, "GetLocalWallet", get_local_wallet_mock)
    monkeypatch.setattr(MyTonCore, "get_destination_addr", get_destination_addr_mock)
    monkeypatch.setattr(WalletModule, "do_move_coins_through_proxy", do_move_coins_through_proxy_mock)

    # Bad args
    output = cli.execute("mgtp", no_color=True)
    assert "usage: mgtp [-h] wallet_name destination amount" in output
    assert "mgtp: error: the following arguments are required: wallet_name, destination, amount" in output
    output = cli.execute("mgtp wallet1", no_color=True)
    assert "mgtp: error: the following arguments are required: destination, amount" in output
    output = cli.execute("mgtp wallet1 dest_addr", no_color=True)
    assert "mgtp: error: the following arguments are required: amount" in output
    output = cli.execute("mgtp wallet1 dest_addr 10 extra", no_color=True)
    assert "mgtp: error: unrecognized arguments: extra" in output
    get_local_wallet_mock.assert_not_called()
    do_move_coins_through_proxy_mock.assert_not_called()
    get_destination_addr_mock.assert_not_called()

    # happy path
    output = cli.execute("mgtp wallet1 dest_addr 10", no_color=True)
    assert "MoveCoinsThroughProxy - OK" in output
    get_local_wallet_mock.assert_called_once_with("wallet1")
    get_destination_addr_mock.assert_called_once_with("dest_addr")
    do_move_coins_through_proxy_mock.assert_called_once_with(
        get_local_wallet_mock.return_value,
        "dest_addr_parsed",
        10.0
    )
