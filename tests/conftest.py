import sys
import types
from pathlib import Path

# Load the HA-free modules without running the packages' __init__.py, which need Home Assistant.
root = Path(__file__).parents[1] / "custom_components"
for name in ("ha_braun_ble", "local_health"):
    package = types.ModuleType(name)
    package.__path__ = [str(root / name)]
    sys.modules[name] = package
