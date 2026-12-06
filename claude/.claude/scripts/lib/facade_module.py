"""Propagate attribute patches (e.g. mock.patch.object) on a facade module to its split submodules."""

import gc
import sys
import types


def install_facade(module_globals, delegates):
    """Install a ModuleType subclass on the calling module that mirrors setattr to `delegates`."""
    mod = sys.modules.get(module_globals.get("__name__"))
    if mod is None or mod.__dict__ is not module_globals:
        mod = next(
            (obj for obj in gc.get_referrers(module_globals) if isinstance(obj, types.ModuleType)),
            None,
        )
    if mod is None:
        return

    class _Facade(types.ModuleType):
        def __setattr__(self, name, value):
            super().__setattr__(name, value)
            for target in delegates:
                if hasattr(target, name):
                    setattr(target, name, value)

    mod.__class__ = _Facade
