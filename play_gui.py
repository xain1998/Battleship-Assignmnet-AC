"""Launch the graphical (tkinter) version of the game.

Run with:  uv run python play_gui.py
(tkinter ships with Python, so no extra dependency is needed.)
"""

from battleship.gui import main

if __name__ == "__main__":
    main()
