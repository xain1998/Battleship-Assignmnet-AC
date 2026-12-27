"""Console interface for two-player homomorphic Battleship (hotseat).

Both players share one terminal and take turns. The program never prints the
opponent's board, any ciphertext, any key, or the numeric result of a shot -- it
shows each player only their own board during setup and their own hit/miss
tracking grid while playing. That is the whole point of the privacy model, so
the user interface respects it too.

Coordinates use a letter for the column (A-J, left to right) and a number for
the row (1-10, top to bottom): e.g. "C4" is column C, row 4.
"""

from __future__ import annotations

from .board import BOARD_SIZE, FLEET_SIZES, Board, Ship, in_bounds, random_fleet
from .engine import Player, setup_game
from .crypto import new_keypair

COLUMNS = "ABCDEFGHIJ"[:BOARD_SIZE]  # column labels A..J


# --------------------------------------------------------------------------- #
# Parsing and rendering
# --------------------------------------------------------------------------- #
def parse_coord(text: str) -> tuple[int, int]:
    """Parse 'C4' -> (row=3, col=2). Raises ValueError on anything malformed."""
    text = text.strip().upper()
    if len(text) < 2 or not text[0].isalpha():
        raise ValueError("Use a column letter then a row number, e.g. C4.")
    col = ord(text[0]) - ord("A")
    try:
        row = int(text[1:]) - 1
    except ValueError:
        raise ValueError("The row must be a number, e.g. C4.")
    if not in_bounds((row, col)):
        raise ValueError(f"Off the board. Columns A-{COLUMNS[-1]}, rows 1-{BOARD_SIZE}.")
    return row, col


def _header() -> str:
    return "   " + " ".join(COLUMNS)


def render_own_board(board: Board) -> str:
    """The owner's view: 'S' for a ship cell, '.' for water."""
    lines = [_header()]
    for r in range(BOARD_SIZE):
        row = " ".join("S" if board.is_occupied(r, c) else "." for c in range(BOARD_SIZE))
        lines.append(f"{r + 1:>2} {row}")
    return "\n".join(lines)


def render_tracking(player: Player) -> str:
    """A player's view of the OPPONENT: 'X' hit, 'o' miss, '.' not yet tried.

    This reveals nothing the player has not legitimately earned by guessing.
    """
    lines = [_header()]
    for r in range(BOARD_SIZE):
        cells = []
        for c in range(BOARD_SIZE):
            if (r, c) in player.hits:
                cells.append("X")
            elif (r, c) in player.guesses:
                cells.append("o")
            else:
                cells.append(".")
        lines.append(f"{r + 1:>2} " + " ".join(cells))
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Fleet setup
# --------------------------------------------------------------------------- #
def read_fleet_manual(name: str) -> list[Ship]:
    """Prompt a player to place each ship by hand, validating as we go."""
    print(f"\n{name}, place your fleet. For each ship enter a start cell and an")
    print("orientation: H (horizontal, to the right) or V (vertical, downward).")
    print("Example:  C4 H")
    ships: list[Ship] = []
    occupied: set[tuple[int, int]] = set()
    for length in FLEET_SIZES:
        while True:
            raw = input(f"  {length}-cell ship (e.g. C4 H): ").strip().upper().split()
            if len(raw) != 2 or raw[1] not in ("H", "V"):
                print("  Enter a cell and H or V, e.g. 'C4 H'.")
                continue
            try:
                row, col = parse_coord(raw[0])
            except ValueError as exc:
                print(f"  {exc}")
                continue
            ship = Ship(row, col, length, raw[1] == "H")
            cells = ship.cells()
            if any(not in_bounds(cell) for cell in cells):
                print("  That ship runs off the board. Try again.")
                continue
            if occupied & cells:
                print("  That ship overlaps one you already placed. Try again.")
                continue
            ships.append(ship)
            occupied |= cells
            break
    return ships


def setup_player(name: str) -> Player:
    """Create one player: choose a placement, then generate their keypair."""
    choice = input(f"{name}, auto-place your fleet at random? [Y/n]: ").strip().lower()
    ships = read_fleet_manual(name) if choice in ("n", "no") else random_fleet()
    board = Board(ships)
    print(f"\n{name}, this is YOUR board (keep it hidden from your opponent):")
    print(render_own_board(board))
    print(f"\nGenerating {name}'s encryption keys... (this can take a few seconds)")
    public_key, secret_key = new_keypair()
    return Player(name=name, board=board, public_key=public_key, secret_key=secret_key)


# --------------------------------------------------------------------------- #
# Game loop
# --------------------------------------------------------------------------- #
def _pause(message: str) -> None:
    """Hotseat handoff: blank the screen a little and wait for the next player."""
    print("\n" * 40)
    input(message)


def play_turn(game) -> dict:
    """Run one player's turn: re-prompt until they make a valid guess."""
    player = game.current
    print(f"\n{player.name}'s turn. Your shots so far ('X' hit, 'o' miss):")
    print(render_tracking(player))
    while True:
        raw = input(f"{player.name}, enter target (e.g. C4): ")
        try:
            row, col = parse_coord(raw)
            return game.guess(row, col)  # raises ValueError on a repeat; turn stays
        except ValueError as exc:
            print(f"Invalid move: {exc}")


def main() -> None:
    print("=" * 60)
    print("HOMOMORPHIC BATTLESHIP  --  two-player hotseat")
    print("=" * 60)
    print("Each board is stored encrypted; a shot reveals only HIT or MISS.")
    print("All roles run in one process for demonstration, so this is NOT a")
    print("real security boundary -- see the README for the trust model.\n")

    name_a = input("Player 1 name [Alice]: ").strip() or "Alice"
    name_b = input("Player 2 name [Bob]: ").strip() or "Bob"
    if name_a == name_b:  # names double as board ids, so keep them distinct
        name_b += " (2)"

    player_a = setup_player(name_a)
    _pause(f"Pass the keyboard to {name_b} and press Enter...")
    player_b = setup_player(name_b)

    game = setup_game(player_a, player_b)
    _pause("Setup complete. Press Enter to start the battle...")

    while True:
        result = play_turn(game)
        outcome = "HIT" if result["hit"] else "MISS"
        print(f"\n>>> {result['attacker']} fires at "
              f"{COLUMNS[result['cell'][1]]}{result['cell'][0] + 1}: {outcome} "
              f"({result['attacker_hits']}/{sum(FLEET_SIZES)} hits)")
        if result["won"]:
            print(f"\n*** {result['attacker']} wins -- the whole enemy fleet is sunk! ***")
            return
        _pause(f"Pass the keyboard to {game.current.name} and press Enter...")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nGame exited.")
