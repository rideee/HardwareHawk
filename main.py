"""HardwareHawk entry point:  python main.py"""

import multiprocessing
import sys

if __name__ == "__main__":
    # Required in the frozen .exe: py-cpuinfo reads CPUID in a helper process, which must not
    # start the whole application again.
    multiprocessing.freeze_support()
    from hardwarehawk.app import run

    sys.exit(run())
