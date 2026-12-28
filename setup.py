import platform
import sysconfig

from setuptools import setup

# On standard CPython the extension uses only the stable ABI, so one wheel
# serves every version from 3.12 on. PyPy and free-threaded builds have no
# compatible stable ABI and get a wheel per version.
stable_abi = platform.python_implementation() == "CPython" and not (
    sysconfig.get_config_var("Py_GIL_DISABLED")
)

setup(
    cffi_modules=["build_ffi.py:ffibuilder"],
    options={"bdist_wheel": {"py_limited_api": "cp312"}} if stable_abi else {},
)
