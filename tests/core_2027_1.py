"""Lets the test package for 2026.10 load on Home Assistant 2027.1.

Drop this, and `addopts` in pyproject.toml, once the package has a release for
2027.1. Home Assistant puts httpx2 in httpx's place, so it has to be imported
before anything else, and two helpers the package imports or patches are gone.
"""

import habluetooth.util
from homeassistant.components import logger

habluetooth.util.recover_adapter = None
logger._clear_logger_overwrites = None
