"""Start the command line from any directory: python C:\\...\\interface\\run.py serve --scenario shaft"""
import sys

from oni_interface.__main__ import main

if __name__ == '__main__':
    sys.exit(main())
