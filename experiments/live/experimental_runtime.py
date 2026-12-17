"""Compatibility entry point for the archived source-checkout command."""

import sys

from continuum.runtime import experimental_runtime as runtime

sys.modules[__name__] = runtime
