import json

import pytest
from pytest_mock import MockerFixture

from mytoncore.models import Config
from mytoncore.mytoncore import MyTonCore
from mytoncore.utils import hex2base64
from modules.custom_overlays import CustomOverlayModule


STATIC_NODE_HEX = "aa" * 32
VALIDATOR_NODE_HEX = "bb" * 32


@pytest.fixture()
def overlay_module(ton):
    return CustomOverlayModule(ton, ton.local)


def _write_config(tmp_path, name, config):
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(config))
    return str(path)


def _mock_validator_console(mocker, ton, run_return="success"):
    vc = mocker.Mock()
    vc.run.return_value = run_return
    ton._validator_console = vc
    return vc


def _mock_validator_config(monkeypatch, adnl_ids):
    adnls = [type("A", (), {"id": i})() for i in adnl_ids]
    monkeypatch.setattr(
        MyTonCore, "GetValidatorConfig",
        lambda self: type("C", (), {"adnl": adnls})(),
    )


def test_parse_config_static_nodes(overlay_module):
    config = {
        STATIC_NODE_HEX: {"msg_sender": True, "msg_sender_priority": 5},
        "cc" * 32: {"block_sender": True},
    }
    result = overlay_module.parse_config("myoverlay", config)
    assert result["name"] == "myoverlay"
    assert len(result["nodes"]) == 2
    msg_node = next(n for n in result["nodes"] if "msg_sender" in n)
    assert msg_node["adnl_id"] == hex2base64(STATIC_NODE_HEX)
    assert msg_node["msg_sender"] is True
    assert msg_node["msg_sender_priority"] == 5
    block_node = next(n for n in result["nodes"] if "block_sender" in n)
    assert block_node["adnl_id"] == hex2base64("cc" * 32)
    assert block_node["block_sender"] is True


def test_parse_config_validators_expands_vset(overlay_module):
    config = {"@validators": True}
    vset = [VALIDATOR_NODE_HEX, "dd" * 32]
    result = overlay_module.parse_config("dyn", config, vset=vset)
    assert result["name"] == "dyn"
    assert [n["adnl_id"] for n in result["nodes"]] == [hex2base64(v) for v in vset]
    assert all(n["msg_sender"] is False for n in result["nodes"])


def test_parse_config_use_quic_default_true_when_absent(overlay_module):
    config = {STATIC_NODE_HEX: {"msg_sender": True, "msg_sender_priority": 1}}
    result = overlay_module.parse_config("o", config)
    assert result["use_quic"] is True


def test_parse_config_use_quic_default_false_when_absent(overlay_module, ton):
    ton.local.db['customOverlaysUseQuic'] = False
    config = {STATIC_NODE_HEX: {"msg_sender": True, "msg_sender_priority": 1}}
    result = overlay_module.parse_config("o", config)
    assert result["use_quic"] is False


def test_parse_config_use_quic_from_config_wins_over_default(overlay_module, ton):
    ton.local.db['customOverlaysUseQuic'] = True
    config = {
        "use_quic": False,
        STATIC_NODE_HEX: {"msg_sender": True, "msg_sender_priority": 1},
    }
    result = overlay_module.parse_config("o", config)
    assert result["use_quic"] is False
    assert len(result["nodes"]) == 1
    assert result["nodes"][0]["adnl_id"] == hex2base64(STATIC_NODE_HEX)


def test_parse_config_use_quic_with_validators(overlay_module, ton):
    ton.local.db['customOverlaysUseQuic'] = True
    config = {"@validators": True, "use_quic": False}
    vset = [VALIDATOR_NODE_HEX]
    result = overlay_module.parse_config("dyn", config, vset=vset)
    assert result["use_quic"] is False
    assert len(result["nodes"]) == 1


def test_parse_config_accept_queries_only_node(overlay_module):
    config = {STATIC_NODE_HEX: {"accept_queries": True}}
    result = overlay_module.parse_config("o", config)
    assert result["nodes"] == [{
        "adnl_id": hex2base64(STATIC_NODE_HEX),
        "accept_queries": True,
    }]


def test_parse_config_accept_queries_with_msg_sender(overlay_module):
    config = {STATIC_NODE_HEX: {"msg_sender": True, "msg_sender_priority": 2, "accept_queries": True}}
    result = overlay_module.parse_config("o", config)
    assert result["nodes"] == [{
        "adnl_id": hex2base64(STATIC_NODE_HEX),
        "msg_sender": True,
        "msg_sender_priority": 2,
        "accept_queries": True,
    }]


def test_parse_config_block_sender_with_msg_sender(overlay_module):
    config = {STATIC_NODE_HEX: {"block_sender": False, "msg_sender": True, "msg_sender_priority": 2}}
    result = overlay_module.parse_config("o", config)
    assert result["nodes"] == [{
        "adnl_id": hex2base64(STATIC_NODE_HEX),
        "block_sender": False,
        "msg_sender": True,
        "msg_sender_priority": 2,
    }]


def test_parse_config_send_queries_omitted_when_absent(overlay_module):
    config = {STATIC_NODE_HEX: {"msg_sender": True, "msg_sender_priority": 1}}
    result = overlay_module.parse_config("o", config)
    assert "send_queries" not in result


def test_parse_config_send_queries_from_config(overlay_module):
    config = {
        "send_queries": True,
        STATIC_NODE_HEX: {"accept_queries": True},
    }
    result = overlay_module.parse_config("o", config)
    assert result["send_queries"] is True
    assert result["nodes"] == [{
        "adnl_id": hex2base64(STATIC_NODE_HEX),
        "accept_queries": True,
    }]


def test_parse_config_unknown_node_type_raises(overlay_module):
    with pytest.raises(Exception, match="Unknown node type"):
        overlay_module.parse_config("o", {STATIC_NODE_HEX: {}})


def test_parse_config_quic_endpoint_on_msg_sender(overlay_module):
    config = {STATIC_NODE_HEX: {"msg_sender": True, "msg_sender_priority": 9, "quic_ip": "192.0.2.20", "quic_port": 31020}}
    result = overlay_module.parse_config("o", config)
    assert result["nodes"] == [{
        "adnl_id": hex2base64(STATIC_NODE_HEX),
        "msg_sender": True,
        "msg_sender_priority": 9,
        "quic_ip": "192.0.2.20",
        "quic_port": 31020,
    }]


@pytest.mark.parametrize("endpoint", [{"quic_ip": "192.0.2.20"}, {"quic_port": 31020}])
def test_parse_config_quic_endpoint_requires_both_fields(overlay_module, endpoint):
    config = {STATIC_NODE_HEX: {"accept_queries": True, **endpoint}}
    with pytest.raises(Exception, match="quic_ip and quic_port must be set together"):
        overlay_module.parse_config("o", config)


def test_add_custom_overlay_emits_query_and_quic_fields(cli, ton, tmp_path, monkeypatch, mocker: MockerFixture):
    config = {
        "send_queries": True,
        STATIC_NODE_HEX: {"msg_sender": False},
        "cc" * 32: {"accept_queries": True, "quic_ip": "192.0.2.20", "quic_port": 31020},
    }
    path = _write_config(tmp_path, "queries_cfg", config)
    _mock_validator_console(mocker, ton)
    _mock_validator_config(monkeypatch, [hex2base64(STATIC_NODE_HEX)])

    output = cli.execute(f"add_custom_overlay queries {path}", no_color=True)
    assert "add_custom_overlay - OK" in output
    emitted = _read_emitted_vc_config(ton, "queries")
    assert emitted["send_queries"] is True
    accept_node = next(n for n in emitted["nodes"] if n["adnl_id"] == hex2base64("cc" * 32))
    assert accept_node["accept_queries"] is True
    assert accept_node["quic_ip"] == "192.0.2.20"
    assert accept_node["quic_port"] == 31020


@pytest.mark.parametrize("config, error", [
    ({STATIC_NODE_HEX: {"accept_queries": True, "quic_ip": "192.0.2.20"}}, "quic_ip and quic_port must be set together"),
    ({"@validators": True, STATIC_NODE_HEX: {"msg_sender": False, "quic_port": 31020}}, "quic_ip and quic_port must be set together"),
    ({STATIC_NODE_HEX: {}}, "Unknown node type"),
])
def test_add_custom_overlay_invalid_config_is_not_saved(cli, ton, tmp_path, mocker: MockerFixture, config, error):
    path = _write_config(tmp_path, "bad_cfg", config)
    vc = _mock_validator_console(mocker, ton)

    output = cli.execute(f"add_custom_overlay bad {path}", no_color=True)
    assert f"Error: {error}" in output
    assert "add_custom_overlay - OK" not in output
    assert "bad" not in ton.get_custom_overlays()
    vc.run.assert_not_called()


def test_add_custom_overlay_bad_args(cli):
    output = cli.execute("add_custom_overlay", no_color=True)
    assert "usage: add_custom_overlay [-h] name path_to_config" in output
    assert "add_custom_overlay: error: the following arguments are required: name, path_to_config" in output
    output = cli.execute("add_custom_overlay only_name", no_color=True)
    assert "add_custom_overlay: error: the following arguments are required: path_to_config" in output
    output = cli.execute("add_custom_overlay name config.json extra", no_color=True)
    assert "add_custom_overlay: error: unrecognized arguments: extra" in output


def test_add_custom_overlay_static(cli, ton, tmp_path, monkeypatch, mocker: MockerFixture):
    config = {STATIC_NODE_HEX: {"msg_sender": True, "msg_sender_priority": 1}}
    path = _write_config(tmp_path, "static_cfg", config)
    vc = _mock_validator_console(mocker, ton)
    _mock_validator_config(monkeypatch, [hex2base64(STATIC_NODE_HEX)])

    output = cli.execute(f"add_custom_overlay myoverlay {path}", no_color=True)
    assert "add_custom_overlay - OK" in output
    assert ton.get_custom_overlays()["myoverlay"] == config
    vc.run.assert_called_once()
    assert vc.run.call_args[0][0].startswith("addcustomoverlay ")


def _read_emitted_vc_config(ton, name):
    with open(ton.tempDir + f'/custom_overlay_{name}.json', 'r') as f:
        return json.load(f)


def test_add_custom_overlay_emits_use_quic_true_by_default(cli, ton, tmp_path, monkeypatch, mocker: MockerFixture):
    config = {STATIC_NODE_HEX: {"msg_sender": True, "msg_sender_priority": 1}}
    path = _write_config(tmp_path, "quic_def_cfg", config)
    _mock_validator_console(mocker, ton)
    _mock_validator_config(monkeypatch, [hex2base64(STATIC_NODE_HEX)])

    cli.execute(f"add_custom_overlay quic_def {path}", no_color=True)
    assert _read_emitted_vc_config(ton, "quic_def")["use_quic"] is True


def test_add_custom_overlay_global_setting_disables_use_quic(cli, ton, tmp_path, monkeypatch, mocker: MockerFixture):
    ton.local.db['customOverlaysUseQuic'] = False
    config = {STATIC_NODE_HEX: {"msg_sender": True, "msg_sender_priority": 1}}
    path = _write_config(tmp_path, "quic_off_cfg", config)
    _mock_validator_console(mocker, ton)
    _mock_validator_config(monkeypatch, [hex2base64(STATIC_NODE_HEX)])

    cli.execute(f"add_custom_overlay quic_off {path}", no_color=True)
    assert _read_emitted_vc_config(ton, "quic_off")["use_quic"] is False


def test_add_custom_overlay_per_overlay_use_quic_wins_over_global(cli, ton, tmp_path, monkeypatch, mocker: MockerFixture):
    ton.local.db['customOverlaysUseQuic'] = False
    config = {
        "use_quic": True,
        STATIC_NODE_HEX: {"msg_sender": True, "msg_sender_priority": 1},
    }
    path = _write_config(tmp_path, "quic_per_cfg", config)
    _mock_validator_console(mocker, ton)
    _mock_validator_config(monkeypatch, [hex2base64(STATIC_NODE_HEX)])

    cli.execute(f"add_custom_overlay quic_per {path}", no_color=True)
    assert _read_emitted_vc_config(ton, "quic_per")["use_quic"] is True


def test_add_custom_overlay_dynamic_validators(cli, ton, tmp_path, mocker: MockerFixture):
    config = {"@validators": True}
    path = _write_config(tmp_path, "dyn_cfg", config)
    vc = _mock_validator_console(mocker, ton)

    output = cli.execute(f"add_custom_overlay dyn {path}", no_color=True)
    assert "Dynamic overlay will be added within 1 minute" in output
    assert "add_custom_overlay - OK" in output
    assert ton.get_custom_overlays()["dyn"] == config
    vc.run.assert_not_called()


@pytest.mark.parametrize("bad_config", [
    {STATIC_NODE_HEX: {"accept_queries": True, "quic_ip": "192.0.2.20"}},
    {"@validators": True, STATIC_NODE_HEX: {"msg_sender": False, "quic_port": 31020}},
])
def test_deploy_custom_overlays_invalid_overlay_does_not_block_next(overlay_module, ton, monkeypatch, mocker: MockerFixture, bad_config):
    ton.set_custom_overlay("bad", bad_config)
    ton.set_custom_overlay("good", {STATIC_NODE_HEX: {"msg_sender": True, "msg_sender_priority": 1}})
    vc = _mock_validator_console(mocker, ton)
    _mock_validator_config(monkeypatch, [hex2base64(STATIC_NODE_HEX)])
    monkeypatch.setattr(MyTonCore, "get_config_34", lambda self: Config(total_validators=0, main_validators=0, start_work_time=100, end_work_time=200, total_weight=None, validators=[]))
    monkeypatch.setattr(MyTonCore, "get_config_36", lambda self: None)
    add_log = mocker.spy(ton.local, "add_log")

    overlay_module.deploy_custom_overlays()

    added = [c.args[0] for c in vc.run.call_args_list if c.args[0].startswith("addcustomoverlay ")]
    assert added == ["addcustomoverlay " + ton.tempDir + "/custom_overlay_good.json"]
    assert any("Failed to deploy custom overlay bad" in c.args[0] for c in add_log.call_args_list)


def test_list_custom_overlays(cli, ton):
    output = cli.execute("list_custom_overlays extra", no_color=True)
    assert "usage: list_custom_overlays [-h]" in output
    assert "list_custom_overlays: error: unrecognized arguments: extra" in output

    output = cli.execute("list_custom_overlays", no_color=True)
    assert "No custom overlays" in output

    ton.set_custom_overlay("foo", {STATIC_NODE_HEX: {"block_sender": True}})
    output = cli.execute("list_custom_overlays", no_color=True)
    assert "Custom overlay foo" in output
    assert STATIC_NODE_HEX in output


def test_delete_custom_overlay(cli, ton, monkeypatch, mocker: MockerFixture):
    ton.set_custom_overlay("static_one", {STATIC_NODE_HEX: {"block_sender": True}})
    ton.set_custom_overlay("dyn_one", {"@validators": True})
    vc = _mock_validator_console(mocker, ton)

    output = cli.execute("delete_custom_overlay", no_color=True)
    assert "usage: delete_custom_overlay [-h] name" in output
    assert "delete_custom_overlay: error: the following arguments are required: name" in output
    output = cli.execute("delete_custom_overlay static_one dyn_one", no_color=True)
    assert "delete_custom_overlay: error: unrecognized arguments: dyn_one" in output
    vc.run.assert_not_called()

    output = cli.execute("delete_custom_overlay static_one", no_color=True)
    assert "delete_custom_overlay - OK" in output
    assert "static_one" not in ton.get_custom_overlays()
    vc.run.assert_called_once_with("delcustomoverlay static_one")

    vc.run.reset_mock()
    output = cli.execute("delete_custom_overlay dyn_one", no_color=True)
    assert "Dynamic overlay will be deleted within 1 minute" in output
    assert "delete_custom_overlay - OK" in output
    assert "dyn_one" not in ton.get_custom_overlays()
    vc.run.assert_not_called()
