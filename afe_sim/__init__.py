"""AFE MuJoCo mixed simulation platform (operation layer + science services)."""

import os

# Headless rendering is the default for servers. A caller can override this.
os.environ.setdefault("MUJOCO_GL", "egl")

__version__ = "0.1.0"
