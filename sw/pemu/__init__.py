"""PEMU protocol emulator: assembler, cycle-accurate model and host helpers."""

import warnings

# `python -m pemu.asm` (and the other tools) run a module this package has
# already imported; runpy's warning about that is harmless, so hide it.
warnings.filterwarnings("ignore", message=r"'pemu\.[a-z_0-9]+' found in sys\.modules", category=RuntimeWarning)

from .asm import AsmError, Program, assemble, assemble_file
from .host import EngineConfig, config_writes, ctrl, load_writes, setup_writes
from .model import Core
