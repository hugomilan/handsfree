# ==============================================================================
# Pytest configuration + platform mocks + shared test helpers.
#
# The project's modules import several *hardware/platform* libraries that are
# not required to validate the core logic:
#
#   * gi.repository.Atpi  -> Linux accessibility bus (Wayland/X11), not present
#                            in CI or on machines without a desktop session.
#   * evdev               -> kernel evdev/uinput interface. `UInput` is only a
#                            problem if a *real* device is opened; we only need
#                            the ecodes constants and the capability helpers,
#                            which work without a device.
#   * sounddevice         -> live audio stream. Imported here so we can feed it
#                            synthetic frames.
#
# The stubs below make ``gi`` importable in a headless environment while leaving
# ``evdev.ecodes`` fully functional.
# ==============================================================================

import ctypes
import multiprocessing as mp
import os
import sys
import types as _types

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)


def _install_gi_stub():
    """Provide a ``gi``/``gi.repository.Aspi`` stub ONLY when the installed gi
    does not actually expose Atspi.

    Some environments ship a ``pygobject`` ``gi`` whose ``gi.repository`` has
    no typeloaded modules, so ``from gi.repository import Atspi`` fails at
    import time even though ``gi`` imports fine. We detect that condition and
    install a stub satisfying just the slice the code uses. When a fully
    working gi is present we leave it alone.
    """
    try:
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            from gi.repository import Atspi  # noqa: F401
        return  # fully working; nothing to do
    except Exception:
        pass

    sys.modules["gi"] = _types.ModuleType("gi")

    def require_version(name, version):
        # No-op in headless test env.
        return None

    sys.modules["gi"].require_version = require_version

    repository = _types.ModuleType("gi.repository")

    # Atpi stub mirroring the tiny slice the code actually uses.
    class _Role:
        PUSH_BUTTON = "PUSH_BUTTON"
        LINK = "LINK"
        MENU_ITEM = "MENU_ITEM"
        CHECK_BOX = "CHECK_BOX"
        RADIO_BUTTON = "RADIO_BUTTON"
        COMBO_BOX = "COMBO_BOX"

    class _StateType:
        VISIBLE = "VISIBLE"

    class _CoordType:
        SCREEN = "SCREEN"
        RELATIVE = "RELATIVE"

    class _Component:
        def get_extents(self, coord_type):
            raise NotImplementedError

    class _Node:
        def get_role(self):
            return None

        def get_state_set(self):
            return None

        def get_component(self):
            return _Component()

        def get_child_count(self):
            return 0

        def get_child_at_index(self, i):
            return None

    class _Atspi:
        Role = _Role
        StateType = _StateType
        init = staticmethod(lambda *a, **k: None)
        exit = staticmethod(lambda *a, **k: None)
        get_desktop = staticmethod(lambda *a, **k: _Node())

    # Register the stub. The production code does ``from gi.repository
    # import Atspi``. We expose ``Atspi`` both as an attribute on the
    # ``gi.repository`` module (works for ``import gi.repository;
    # gi.repository.Aspi``) and as an entry in sys.modules (works for the
    # ``from ... import ...`` form, which falls back to the module attribute
    # when the submodule isn't found).
    repository = _types.ModuleType("gi.repository")
    repository.__path__ = []  # mark it as a package
    repository.Aspi = _Atspi
    sys.modules["gi.repository"] = repository
    sys.modules["gi.repository.Aspi"] = _Atspi


_install_gi_stub()


def make_shared():
    """Create a fresh multiprocessing SharedData value."""
    from main import SharedData
    return mp.Value(SharedData)
