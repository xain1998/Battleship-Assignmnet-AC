"""Tkinter GUI for two-player homomorphic Battleship (hotseat).

This is a thin front end over the existing engine. It builds Players, calls
`setup_game()` and `Game.guess()` exactly as the console CLI does, and obeys the
same privacy rule: it never shows the opponent's board, any ciphertext, or any
key. All cryptography and all game rules stay in board.py / crypto.py /
engine.py -- this file only draws 10x10 grids and turns clicks into engine
calls.

Flow: welcome -> each player places a fleet (with a hand-off screen in between
so nobody sees the other's board) -> keys are generated and both boards
encrypted -> players alternate turns, each firing one shot, until someone hits
all 16 cells.

tkinter ships with Python, so the GUI adds no new dependency.
"""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox

from .board import BOARD_SIZE, FLEET_SIZES, Board, Ship, in_bounds, random_fleet
from .engine import new_player, setup_game

COLUMNS = "ABCDEFGHIJ"[:BOARD_SIZE]  # column labels A..J, matching the CLI

# Cell colours (kept in one place so the two grids look like one system).
C_WATER = "#dbeafe"    # own untouched water
C_SHIP = "#334155"     # own ship cell
C_HIT = "#dc2626"      # a hit (on either grid)
C_MISS = "#94a3b8"     # a miss (on either grid)
C_UNKNOWN = "#e2e8f0"  # opponent cell not yet fired at


def cell_name(row: int, col: int) -> str:
    """(row, col) -> 'C4' style label, for status messages."""
    return f"{COLUMNS[col]}{row + 1}"


class Grid(tk.Frame):
    """A labelled 10x10 button grid.

    `on_click(row, col)` is called when a cell is pressed; pass None for a
    display-only grid (the player's own board). Cells are recoloured via
    `set_cell`; we never disable buttons (disabled buttons render grey on
    Windows and lose their colour), so the click handler ignores cells that are
    not legal to click.
    """

    def __init__(self, master: tk.Misc, on_click=None):
        super().__init__(master)
        self.buttons: list[list[tk.Button]] = []

        tk.Label(self, text="", width=2).grid(row=0, column=0)
        for c, letter in enumerate(COLUMNS):
            tk.Label(self, text=letter, width=2, font=("Consolas", 10, "bold")).grid(
                row=0, column=c + 1
            )
        for r in range(BOARD_SIZE):
            tk.Label(self, text=str(r + 1), width=2, font=("Consolas", 10, "bold")).grid(
                row=r + 1, column=0
            )
            row_buttons: list[tk.Button] = []
            for c in range(BOARD_SIZE):
                cmd = (lambda rr=r, cc=c: on_click(rr, cc)) if on_click else None
                b = tk.Button(
                    self, width=2, height=1, relief="ridge",
                    font=("Consolas", 11, "bold"), command=cmd,
                )
                b.grid(row=r + 1, column=c + 1, padx=1, pady=1)
                row_buttons.append(b)
            self.buttons.append(row_buttons)

    def set_cell(self, r: int, c: int, bg: str, text: str = "", fg: str = "black") -> None:
        self.buttons[r][c].config(bg=bg, activebackground=bg, text=text, fg=fg)


class App:
    """The whole GUI: one window whose single content frame is rebuilt per screen."""

    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Homomorphic Battleship")
        self.container = tk.Frame(root, padx=18, pady=16)
        self.container.pack()

        self.names = ["Alice", "Bob"]
        self.fleets: list[list[Ship] | None] = [None, None]
        self.game = None
        self.show_welcome()

    def _clear(self) -> None:
        for w in self.container.winfo_children():
            w.destroy()

    # ------------------------------------------------------------------ #
    # Welcome
    # ------------------------------------------------------------------ #
    def show_welcome(self) -> None:
        self._clear()
        tk.Label(self.container, text="Homomorphic Battleship",
                 font=("Segoe UI", 18, "bold")).pack(pady=(0, 4))
        tk.Label(
            self.container,
            text="Two-player hotseat. Each board is encrypted with Paillier;\n"
                 "only single-cell hit/miss results are ever revealed.",
            font=("Segoe UI", 9), justify="center",
        ).pack(pady=(0, 12))

        form = tk.Frame(self.container)
        form.pack()
        self.name_vars: list[tk.StringVar] = []
        for i, default in enumerate(self.names):
            tk.Label(form, text=f"Player {i + 1} name:").grid(
                row=i, column=0, sticky="e", padx=4, pady=2
            )
            v = tk.StringVar(value=default)
            tk.Entry(form, textvariable=v, width=18).grid(row=i, column=1, padx=4, pady=2)
            self.name_vars.append(v)

        tk.Button(self.container, text="Start  \u2192", font=("Segoe UI", 11, "bold"),
                  command=self.start).pack(pady=12)

    def start(self) -> None:
        self.names = [
            v.get().strip() or f"Player {i + 1}" for i, v in enumerate(self.name_vars)
        ]
        self.fleets = [None, None]
        self.place_index = 0
        self.show_place_handoff()

    # ------------------------------------------------------------------ #
    # Fleet placement (with a hand-off screen before each player)
    # ------------------------------------------------------------------ #
    def show_place_handoff(self) -> None:
        self._clear()
        name = self.names[self.place_index]
        tk.Label(self.container, text="Fleet setup", font=("Segoe UI", 16, "bold")).pack(
            pady=(0, 8)
        )
        tk.Label(
            self.container,
            text=f"{name}, it's your turn to place ships.\n"
                 "Make sure the other player isn't looking at the screen.",
            font=("Segoe UI", 11), justify="center",
        ).pack(pady=8)
        tk.Button(self.container, text=f"I'm {name} \u2014 place my fleet",
                  font=("Segoe UI", 11, "bold"), command=self.show_placement).pack(pady=12)

    def show_placement(self) -> None:
        # Also used as the "Clear" action: it resets all placement state.
        self._clear()
        self.place_ships: list[Ship] = []
        self.place_occupied: set[tuple[int, int]] = set()
        self.orient_h = True
        name = self.names[self.place_index]

        tk.Label(self.container, text=f"{name}: place your fleet",
                 font=("Segoe UI", 14, "bold")).pack()
        self.place_info = tk.Label(self.container, font=("Segoe UI", 10))
        self.place_info.pack(pady=4)

        self.place_grid = Grid(self.container, on_click=self.place_click)
        self.place_grid.pack(pady=6)

        ctrl = tk.Frame(self.container)
        ctrl.pack(pady=6)
        self.orient_btn = tk.Button(ctrl, text="Orientation: Horizontal", width=22,
                                    command=self.toggle_orient)
        self.orient_btn.grid(row=0, column=0, padx=4)
        tk.Button(ctrl, text="Random", width=10, command=self.place_random).grid(
            row=0, column=1, padx=4
        )
        tk.Button(ctrl, text="Clear", width=10, command=self.show_placement).grid(
            row=0, column=2, padx=4
        )

        self.ready_btn = tk.Button(self.container, text="Ready  \u2192",
                                   font=("Segoe UI", 11, "bold"), state="disabled",
                                   command=self.finish_placement)
        self.ready_btn.pack(pady=8)
        self.refresh_placement()

    def refresh_placement(self) -> None:
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                occ = (r, c) in self.place_occupied
                self.place_grid.set_cell(r, c, C_SHIP if occ else C_WATER)
        placed = len(self.place_ships)
        if placed < len(FLEET_SIZES):
            nxt = FLEET_SIZES[placed]
            self.place_info.config(
                text=f"Place ship {placed + 1} of {len(FLEET_SIZES)} \u2014 length {nxt}. "
                     "Click its top/left cell."
            )
            self.ready_btn.config(state="disabled")
        else:
            self.place_info.config(text="All ships placed. Click Ready, or Clear to redo.")
            self.ready_btn.config(state="normal")

    def place_click(self, r: int, c: int) -> None:
        placed = len(self.place_ships)
        if placed >= len(FLEET_SIZES):
            return
        ship = Ship(r, c, FLEET_SIZES[placed], self.orient_h)
        cells = ship.cells()
        if not all(in_bounds(cell) for cell in cells):
            messagebox.showwarning(
                "Off board", "That ship runs off the edge. Try another cell or orientation."
            )
            return
        if self.place_occupied & cells:
            messagebox.showwarning(
                "Overlap", "That ship overlaps one you have already placed."
            )
            return
        self.place_ships.append(ship)
        self.place_occupied |= cells
        self.refresh_placement()

    def toggle_orient(self) -> None:
        self.orient_h = not self.orient_h
        self.orient_btn.config(
            text=f"Orientation: {'Horizontal' if self.orient_h else 'Vertical'}"
        )

    def place_random(self) -> None:
        self.place_ships = list(random_fleet())
        self.place_occupied = set().union(*(s.cells() for s in self.place_ships))
        self.refresh_placement()

    def finish_placement(self) -> None:
        # Board(...) re-validates the whole fleet -- the same gate the CLI uses.
        # Our incremental checks already guarantee it, but this keeps one source
        # of truth for what a legal fleet is.
        Board(list(self.place_ships))
        self.fleets[self.place_index] = list(self.place_ships)
        if self.place_index == 0:
            self.place_index = 1
            self.show_place_handoff()
        else:
            self.build_game()

    # ------------------------------------------------------------------ #
    # Key generation + encryption (slow, so run off the UI thread)
    # ------------------------------------------------------------------ #
    def build_game(self) -> None:
        self._clear()
        tk.Label(self.container, text="Setting up encryption\u2026",
                 font=("Segoe UI", 14, "bold")).pack(pady=20)
        tk.Label(
            self.container,
            text="Generating Paillier keys and encrypting both boards.\n"
                 "This takes a few seconds.",
            font=("Segoe UI", 10), justify="center",
        ).pack(pady=8)

        self._pending_game = None
        self._build_error: Exception | None = None
        threading.Thread(target=self._build_worker, daemon=True).start()
        self.root.after(150, self._check_build)

    def _build_worker(self) -> None:
        try:
            pa = new_player(self.names[0], ships=self.fleets[0])
            pb = new_player(self.names[1], ships=self.fleets[1])
            self._pending_game = setup_game(pa, pb)
        except Exception as e:  # don't let a worker-thread crash kill the GUI silently
            self._build_error = e

    def _check_build(self) -> None:
        if self._build_error is not None:
            messagebox.showerror("Setup failed", str(self._build_error))
            self.show_welcome()
            return
        if self._pending_game is None:
            self.root.after(150, self._check_build)
            return
        self.game = self._pending_game
        self.show_turn_handoff()

    # ------------------------------------------------------------------ #
    # Playing turns
    # ------------------------------------------------------------------ #
    def show_turn_handoff(self) -> None:
        self._clear()
        name = self.game.current.name
        tk.Label(self.container, text=f"{name}'s turn",
                 font=("Segoe UI", 16, "bold")).pack(pady=(0, 8))
        tk.Label(self.container,
                 text="Pass the device so the other player can't see your board.",
                 font=("Segoe UI", 11)).pack(pady=8)
        tk.Button(self.container, text=f"I'm {name} \u2014 show my board",
                  font=("Segoe UI", 11, "bold"), command=self.show_turn).pack(pady=12)

    def show_turn(self) -> None:
        self._clear()
        self.turn_locked = False
        me = self.game.current
        foe = self.game.opponent

        tk.Label(self.container, text=f"{me.name} \u2014 fire at {foe.name}",
                 font=("Segoe UI", 14, "bold")).pack()
        self.turn_status = tk.Label(self.container,
                                    text="Click a cell on the right-hand grid to fire.",
                                    font=("Segoe UI", 10))
        self.turn_status.pack(pady=4)

        boards = tk.Frame(self.container)
        boards.pack(pady=6)

        left = tk.Frame(boards)
        left.grid(row=0, column=0, padx=10)
        tk.Label(left, text="Your fleet", font=("Segoe UI", 10, "bold")).pack()
        own = Grid(left)
        own.pack()
        self._draw_own(own, me, foe)

        right = tk.Frame(boards)
        right.grid(row=0, column=1, padx=10)
        tk.Label(right, text=f"{foe.name}'s waters", font=("Segoe UI", 10, "bold")).pack()
        self.track = Grid(right, on_click=self.fire)
        self.track.pack()
        self._draw_track(self.track, me)

        self.continue_btn = tk.Button(self.container, text="End turn  \u2192",
                                      state="disabled", font=("Segoe UI", 11, "bold"),
                                      command=self.show_turn_handoff)
        self.continue_btn.pack(pady=8)

    def _draw_own(self, grid: Grid, me, foe) -> None:
        # Own board: my ships, plus any incoming shots the opponent has fired at
        # me (foe.guesses / foe.hits are all cells on MY board).
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if (r, c) in foe.hits:
                    grid.set_cell(r, c, C_HIT, "X", fg="white")
                elif (r, c) in foe.guesses:
                    grid.set_cell(r, c, C_MISS, "o", fg="white")
                elif me.board.is_occupied(r, c):
                    grid.set_cell(r, c, C_SHIP)
                else:
                    grid.set_cell(r, c, C_WATER)

    def _draw_track(self, grid: Grid, me) -> None:
        # My view of the opponent: only what I have earned by firing.
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if (r, c) in me.hits:
                    grid.set_cell(r, c, C_HIT, "X", fg="white")
                elif (r, c) in me.guesses:
                    grid.set_cell(r, c, C_MISS, "o", fg="white")
                else:
                    grid.set_cell(r, c, C_UNKNOWN)

    def fire(self, r: int, c: int) -> None:
        if self.turn_locked:
            return
        me = self.game.current  # attacker, before the engine advances the turn
        if (r, c) in me.guesses:
            return  # already tried this cell; ignore the click

        try:
            result = self.game.guess(r, c)
        except ValueError as e:  # off-board is impossible from the grid, but be safe
            self.turn_status.config(text=str(e))
            return

        self.turn_locked = True  # one shot per turn
        self._draw_track(self.track, me)
        word = "HIT!" if result["hit"] else "miss."
        self.turn_status.config(
            text=f"{cell_name(r, c)} \u2014 {word}   ({result['attacker_hits']}/16 hit)"
        )

        if result["won"]:
            self.continue_btn.config(state="disabled")
            self.root.after(500, lambda: self.show_gameover(me.name))
        else:
            self.continue_btn.config(state="normal")

    # ------------------------------------------------------------------ #
    # Game over
    # ------------------------------------------------------------------ #
    def show_gameover(self, winner: str) -> None:
        self._clear()
        tk.Label(self.container, text="Game over", font=("Segoe UI", 18, "bold")).pack(
            pady=(0, 8)
        )
        tk.Label(self.container, text=f"{winner} wins \u2014 all 16 cells hit!",
                 font=("Segoe UI", 14)).pack(pady=8)
        btns = tk.Frame(self.container)
        btns.pack(pady=12)
        tk.Button(btns, text="Play again", font=("Segoe UI", 11, "bold"),
                  command=self.show_welcome).grid(row=0, column=0, padx=6)
        tk.Button(btns, text="Quit", font=("Segoe UI", 11),
                  command=self.root.destroy).grid(row=0, column=1, padx=6)


def main() -> None:
    root = tk.Tk()
    try:
        root.tk.call("tk", "scaling", 1.2)  # a little larger on high-DPI screens
    except tk.TclError:
        pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
