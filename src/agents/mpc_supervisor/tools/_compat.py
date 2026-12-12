"""Forward historical package names to canonical modules without duplicate classes."""
from importlib import import_module
import sys


def alias_package(old_name, canonical_name, submodules=()):
    package = import_module(canonical_name)
    # Resolve all children first: a missing optional dependency must not leave
    # partially installed aliases or manufacture a replacement implementation.
    children = {name: import_module(canonical_name + '.' + name) for name in submodules}
    for name, module in children.items():
        sys.modules[old_name + '.' + name] = module
    sys.modules[old_name] = package
