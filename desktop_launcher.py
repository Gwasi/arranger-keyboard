import multiprocessing
import os
import sys

if not getattr(sys, "frozen", False):
    sys.path.insert(
        0,
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "arranger_keyboard"),
    )

if __name__ == "__main__":
    # VST3 plugins run in helper processes started with "spawn"; the guard
    # keeps those helpers from opening a second keyboard window.
    multiprocessing.freeze_support()
    from pgui import main
    main()
