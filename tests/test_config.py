import logging
from pathlib import Path
from src.config import AppConfig


def test_load_example_config():
    example_path = Path(__file__).resolve().parent.parent / "config.example.yaml"
    config = AppConfig.load(example_path)

    assert config.printer.ip == "192.168.1.100"
    assert config.printer.port == 9100
    assert config.printer.dpi == 300
    assert config.printer.label_size == [4.0, 6.0]
    assert config.printer.gap == [0.12, 0.0]
    assert config.daemon.port == 8631
    assert config.daemon.host == "0.0.0.0"
    assert config.daemon.dither_mode == "floyd-steinberg"
    assert config.daemon.log_level == "INFO"
    assert config.daemon.enable_notifications is True


def test_load_missing_config_falls_back_with_warning(tmp_path, caplog):
    missing_path = tmp_path / "nonexistent.yaml"
    with caplog.at_level(logging.WARNING):
        config = AppConfig.load(missing_path)

    assert config.printer.ip == "192.168.1.100"
    assert config.daemon.port == 8631
    assert any("not found" in rec.message for rec in caplog.records)
