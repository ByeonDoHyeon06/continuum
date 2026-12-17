"""Compatibility entry point for the archived source-checkout command."""

import sys

from continuum.runtime import native_verification as runtime

sys.modules[__name__] = runtime
