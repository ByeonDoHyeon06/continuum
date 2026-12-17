"""Compatibility entry point for the archived source-checkout command."""

import sys

from continuum.runtime import native_canary as runtime

if __name__ == '__main__':
    raise SystemExit(runtime.main())

else:
    sys.modules[__name__] = runtime
