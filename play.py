"""Convenience launcher so you can run `python play.py` or `uv run play.py`."""

from battleship.cli import main

if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nGame exited.")
