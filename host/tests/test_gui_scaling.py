from __future__ import annotations

from stm32daq.gui.scaling import ChannelScalingDialog
from stm32daq.units import ChannelFormat, default_format


def test_dialog_returns_only_overrides(qapp) -> None:
    defaults = {"A0": default_format(811, "V"), "A1": default_format(811, "V")}
    dialog = ChannelScalingDialog(["A0", "A1"], {}, defaults)

    dialog.table.item(0, 1).setText("0.0061")
    dialog.table.item(0, 2).setText("-2")
    dialog.table.item(0, 3).setText("bar")
    dialog.table.item(0, 4).setText("2")

    formats = dialog.result_formats()
    assert formats["A0"] == ChannelFormat(0.0061, -2.0, "bar", 2)
    assert "A1" not in formats


def test_reset_row_removes_override(qapp) -> None:
    defaults = {"A0": default_format(811, "V")}
    dialog = ChannelScalingDialog(
        ["A0"], {"A0": ChannelFormat(0.01, 0.0, "bar", 2)}, defaults
    )
    assert "A0" in dialog.result_formats()

    dialog._reset_row(0)
    assert "A0" not in dialog.result_formats()


def test_invalid_fields_fall_back_to_default(qapp) -> None:
    defaults = {"A0": default_format(811, "V")}
    dialog = ChannelScalingDialog(["A0"], {}, defaults)

    dialog.table.item(0, 1).setText("not-a-number")
    dialog.table.item(0, 4).setText("abc")

    formats = dialog.result_formats()
    # both fields fall back to the default, so there is no override
    assert "A0" not in formats
