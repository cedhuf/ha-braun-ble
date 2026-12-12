import sys
import types
from pathlib import Path

# Load the HA-free modules without running the packages' __init__.py, which need Home Assistant.
root = Path(__file__).parents[1] / "custom_components"
for name in ("local_health", "local_health/devices", "local_health/devices/braun", "local_health/importers"):
    package = types.ModuleType(name.replace("/", "."))
    package.__path__ = [str(root / name)]
    sys.modules[name.replace("/", ".")] = package
