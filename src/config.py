import logging
from pathlib import Path
from typing import List, Union
import yaml
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

class PrinterConfig(BaseModel):
    ip: str = "192.168.1.100"
    port: int = 9100
    timeout: int = 5
    dpi: int = 300
    label_size: List[float] = Field(default_factory=lambda: [4.0, 6.0])
    gap: List[float] = Field(default_factory=lambda: [0.12, 0.0])

class DaemonConfig(BaseModel):
    port: int = 8631
    host: str = "0.0.0.0"
    dither_mode: str = "floyd-steinberg"  # "floyd-steinberg" or "threshold"
    log_level: str = "INFO"
    enable_notifications: bool = True

class AppConfig(BaseModel):
    printer: PrinterConfig = Field(default_factory=PrinterConfig)
    daemon: DaemonConfig = Field(default_factory=DaemonConfig)

    @classmethod
    def load(cls, path: Union[str, Path]) -> "AppConfig":
        path = Path(path)
        if not path.exists():
            logger.warning(
                "Configuration file '%s' not found; falling back to default settings "
                "(printer.ip=%s). Copy config.example.yaml to config.yaml to customize.",
                path,
                PrinterConfig().ip,
            )
            return cls()
        with open(path, "r") as f:
            data = yaml.safe_load(f) or {}
        return cls(**data)
