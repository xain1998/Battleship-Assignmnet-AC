"""Two-player homomorphic Battleship.

Public surface, so tests and the CLI can import from the package root:
"""

from .board import (
    BOARD_SIZE,
    FLEET_SIZES,
    OCCUPIED_CELLS,
    Board,
    InvalidFleet,
    Ship,
    random_fleet,
    validate_fleet,
)
from .crypto import Evaluator, encrypt_board, new_keypair, read_result
from .engine import Game, Player, new_player, setup_game

__all__ = [
    "BOARD_SIZE",
    "FLEET_SIZES",
    "OCCUPIED_CELLS",
    "Board",
    "InvalidFleet",
    "Ship",
    "random_fleet",
    "validate_fleet",
    "Evaluator",
    "encrypt_board",
    "new_keypair",
    "read_result",
    "Game",
    "Player",
    "new_player",
    "setup_game",
]
