"""Plaintext board model: ships, placement validation, and the fleet rules.

Nothing in this module is secret or encrypted. A `Board` is private to the
player who owns it and is never shared with the opponent. All of the
cryptography lives in `crypto.py`; keeping the board logic separate here makes
both halves easier to read, test and explain.

Fleet rules come straight from ASSIGNMENT.md:
  * a 10x10 board,
  * exactly five ships of sizes 5, 4, 3, 2 and 2 (16 occupied cells total),
  * each ship straight (horizontal or vertical) and entirely in bounds,
  * ships may not overlap, but they MAY touch (so we do not forbid adjacency).
"""

from __future__ import annotations

from dataclasses import dataclass
from secrets import randbelow

BOARD_SIZE = 10                       # grid is BOARD_SIZE x BOARD_SIZE, indices 0..9
FLEET_SIZES = (5, 4, 3, 2, 2)         # the assignment fleet, NOT the commercial fleet
OCCUPIED_CELLS = sum(FLEET_SIZES)     # 16 cells; hitting all of them wins the game


class InvalidFleet(ValueError):
    """Raised when a set of ships breaks any placement rule."""


@dataclass(frozen=True)
class Ship:
    """A single straight ship.

    row, col    -- coordinates of the ship's first (top- or left-most) cell
    length      -- number of cells it occupies
    horizontal  -- True: the ship extends along increasing column (to the right);
                   False: it extends along increasing row (downward).
    """

    row: int
    col: int
    length: int
    horizontal: bool

    def cells(self) -> set[tuple[int, int]]:
        """Return the set of (row, col) cells this ship occupies."""
        if self.horizontal:
            return {(self.row, self.col + i) for i in range(self.length)}
        return {(self.row + i, self.col) for i in range(self.length)}


def in_bounds(cell: tuple[int, int]) -> bool:
    """True if a (row, col) cell sits on the board."""
    row, col = cell
    return 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE


def validate_fleet(ships: list[Ship]) -> set[tuple[int, int]]:
    """Check a whole fleet against every placement rule.

    Returns the set of occupied cells on success, or raises `InvalidFleet` with a
    human-readable reason on the first rule that is broken. We check:
      1. the ship sizes are exactly FLEET_SIZES,
      2. every cell of every ship is in bounds,
      3. no two ships overlap (touching is allowed, so there is deliberately no
         adjacency/gap check here).
    """
    sizes = sorted((s.length for s in ships), reverse=True)
    if sizes != sorted(FLEET_SIZES, reverse=True):
        raise InvalidFleet(
            f"Fleet must have ship sizes {FLEET_SIZES}, got {tuple(sizes)}."
        )

    occupied: set[tuple[int, int]] = set()
    for ship in ships:
        cells = ship.cells()
        for cell in cells:
            if not in_bounds(cell):
                raise InvalidFleet(f"Ship {ship} runs off the board at {cell}.")
        clash = occupied & cells
        if clash:
            raise InvalidFleet(f"Ships overlap at {sorted(clash)}.")
        occupied |= cells
    return occupied


class Board:
    """A player's own 10x10 board: which cells its ships occupy.

    Construction validates the fleet, so a `Board` object is always a legal
    placement. The board is plaintext and private to its owner.
    """

    def __init__(self, ships: list[Ship]):
        self.ships: list[Ship] = list(ships)
        self.occupied: set[tuple[int, int]] = validate_fleet(self.ships)

    def is_occupied(self, row: int, col: int) -> bool:
        return (row, col) in self.occupied

    def bit_grid(self) -> list[list[int]]:
        """Row-major list of 0/1 ints: 1 where a ship sits, else 0.

        This is the only view `crypto.py` needs in order to encrypt the board
        cell by cell.
        """
        return [
            [1 if (r, c) in self.occupied else 0 for c in range(BOARD_SIZE)]
            for r in range(BOARD_SIZE)
        ]


def random_fleet(randbelow=randbelow) -> list[Ship]:
    """Return a randomly placed, fully legal fleet.

    `secrets.randbelow` is the default source of randomness (not the `random`
    module) so a placement cannot be predicted from a known PRNG seed -- a small
    nod to not leaking board information. The parameter is injectable so tests
    and the demo transcript can pass a seeded generator for reproducibility.

    The board is small, so a bounded retry loop finds a non-overlapping layout
    almost immediately.
    """
    while True:
        ships: list[Ship] = []
        occupied: set[tuple[int, int]] = set()
        placed_all = True
        for length in FLEET_SIZES:
            for _ in range(200):  # bounded attempts for this ship
                horizontal = randbelow(2) == 0
                if horizontal:
                    row = randbelow(BOARD_SIZE)
                    col = randbelow(BOARD_SIZE - length + 1)
                else:
                    row = randbelow(BOARD_SIZE - length + 1)
                    col = randbelow(BOARD_SIZE)
                ship = Ship(row, col, length, horizontal)
                cells = ship.cells()
                if occupied & cells:
                    continue  # overlaps an existing ship; try again
                ships.append(ship)
                occupied |= cells
                break
            else:
                placed_all = False  # could not place this ship; restart the fleet
                break
        if placed_all:
            return ships
