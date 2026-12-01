"""Headless path guards for the installed GUI acceptance driver."""
import importlib.util
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]


def driver_module():
    path = ROOT / "tools" / "spinforge_gui_acceptance.py"
    spec = importlib.util.spec_from_file_location("spinforge_gui_acceptance", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_new_output_is_disjoint_and_exclusive(tmp_path):
    driver = driver_module()
    kit = tmp_path / "kit"
    kit.mkdir()
    with pytest.raises(driver.AcceptanceError):
        driver.new_output(kit / "inside", kit)
    output = driver.new_output(tmp_path / "report", kit)
    assert output.is_dir()
    with pytest.raises(driver.AcceptanceError):
        driver.new_output(output, kit)
