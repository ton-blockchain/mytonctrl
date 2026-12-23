import pytest

from mytoninstaller.__main__ import _parse_general_args


def test_parse_general_args_accepts_shell_boolean_values():
    args = _parse_general_args([
        "-u",
        "alice",
        "-t",
        "false",
        "--dump",
        "true",
        "-m",
        "validator",
        "--only-mtc",
        "false",
        "--only-node",
        "true",
        "--backup",
        "none",
    ])

    assert args.user == "alice"
    assert args.telemetry is False
    assert args.dump is True
    assert args.mode == "validator"
    assert args.only_mtc is False
    assert args.only_node is True
    assert args.backup == "none"


def test_parse_general_args_accepts_flag_booleans():
    args = _parse_general_args(["-t", "--dump", "--only-mtc", "--only-node"])

    assert args.telemetry is False
    assert args.dump is True
    assert args.only_mtc is True
    assert args.only_node is True


@pytest.mark.parametrize("option", ["--user", "--command", "--event", "--mode"])
def test_parse_general_args_rejects_removed_long_options(option):
    with pytest.raises(SystemExit):
        _parse_general_args([option, "value"])


def test_get_node_start_command_preserves_equals_in_flag_values(monkeypatch):
    from mytoninstaller import node_args

    monkeypatch.setattr(
        node_args,
        "get_validator_service",
        lambda: "[Service]\nExecStart=/usr/bin/validator-engine --verbosity=3 --threads 4\n",
    )
    assert node_args.get_node_start_command() == "/usr/bin/validator-engine --verbosity=3 --threads 4"


def test_get_node_args_handles_multiple_spaces():
    from mytoninstaller import node_args

    parsed = node_args.get_node_args("/usr/bin/validator-engine  --threads  4 --verbosity 3")
    assert parsed == {"--threads": ["4"], "--verbosity": ["3"]}
