"""Generate a reproducible example game transcript -- no boards or keys shown.

This uses a SEEDED `random` generator and tiny 512-bit keys so the run is fast
and repeatable for documentation only. Real play (play.py) uses secrets-based
randomness and 2048-bit keys.

    python demo_transcript.py            # print the transcript
    python demo_transcript.py > TRANSCRIPT.md
"""

from __future__ import annotations

import random

from battleship.board import BOARD_SIZE, FLEET_SIZES, Board, random_fleet
from battleship.cli import COLUMNS
from battleship.crypto import new_keypair
from battleship.engine import Player, setup_game

SEED = 2026
FLEET_TOTAL = sum(FLEET_SIZES)


def cell_name(cell: tuple[int, int]) -> str:
    row, col = cell
    return f"{COLUMNS[col]}{row + 1}"


def main() -> None:
    rng = random.Random(SEED)
    randbelow = lambda n: rng.randrange(n)  # seeded stand-in for secrets.randbelow

    alice = Player("Alice", Board(random_fleet(randbelow)), *new_keypair(512))
    bob = Player("Bob", Board(random_fleet(randbelow)), *new_keypair(512))
    game = setup_game(alice, bob)

    # Each attacker fires at cells in its own shuffled order (unique guesses).
    all_cells = [(r, c) for r in range(BOARD_SIZE) for c in range(BOARD_SIZE)]
    order = {"Alice": all_cells[:], "Bob": all_cells[:]}
    rng.shuffle(order["Alice"])
    rng.shuffle(order["Bob"])
    idx = {"Alice": 0, "Bob": 0}

    print("# Example game transcript")
    print()
    print("Seeded demo (seed = %d, tiny 512-bit keys for speed). No board layout,"
          % SEED)
    print("ciphertext or key is ever shown -- only the public shot and its HIT/MISS.")
    print(f"Fleet sizes {FLEET_SIZES} = {FLEET_TOTAL} cells to sink.")
    print()
    print("```")
    turn = 0
    while True:
        name = game.current.name
        cell = order[name][idx[name]]
        idx[name] += 1
        result = game.guess(*cell)
        turn += 1
        mark = "HIT " if result["hit"] else "miss"
        print(f"{turn:>3}. {name:<5} -> {cell_name(cell):<3} {mark}"
              f"  ({result['attacker_hits']:>2}/{FLEET_TOTAL})")
        if result["won"]:
            print("```")
            print()
            print(f"**{name} wins** after sinking all {FLEET_TOTAL} enemy cells "
                  f"in {idx[name]} shots.")
            return


if __name__ == "__main__":
    main()
