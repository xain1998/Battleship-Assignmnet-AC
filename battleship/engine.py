"""Game engine: players, turns, hit tracking and the win condition.

The engine ties together the two halves of the system:
  * the plaintext `Board`, private to each player (board.py), and
  * the encrypted board held by the `Evaluator` (crypto.py).

It enforces every rule that is NOT cryptographic: guesses must be on the board
and not repeated, turns alternate, and a player wins the instant they have hit
all 16 of the opponent's occupied cells. Invalid or repeated guesses are
rejected WITHOUT consuming a turn.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .board import BOARD_SIZE, OCCUPIED_CELLS, Board, random_fleet
from .crypto import Evaluator, encrypt_board, new_keypair, read_result


@dataclass
class Player:
    """One player: their private board, their keypair, and their progress.

    `public_key`/`secret_key` are this player's OWN Paillier keypair. The key is
    used to encrypt and later decrypt *their own* board -- a player never holds a
    key to the opponent's board, so they can never decrypt it. `guesses` records
    every cell this player has fired at; `hits` is the subset that were hits.
    """

    name: str
    board: Board
    public_key: object
    secret_key: object
    guesses: set[tuple[int, int]] = field(default_factory=set)
    hits: set[tuple[int, int]] = field(default_factory=set)

    @property
    def won(self) -> bool:
        return len(self.hits) == OCCUPIED_CELLS


def new_player(name: str, ships=None, n_length: int | None = None) -> Player:
    """Build a player with a keypair and a board (random fleet if none given)."""
    board = Board(ships) if ships is not None else Board(random_fleet())
    public_key, secret_key = new_keypair(n_length) if n_length else new_keypair()
    return Player(name=name, board=board, public_key=public_key, secret_key=secret_key)


class Game:
    """Drives alternating turns between two players against one Evaluator."""

    def __init__(self, player_a: Player, player_b: Player, evaluator: Evaluator):
        self.players: tuple[Player, Player] = (player_a, player_b)
        self.evaluator = evaluator
        self._turn = 0  # index into self.players whose turn it is

    @property
    def current(self) -> Player:
        return self.players[self._turn]

    @property
    def opponent(self) -> Player:
        return self.players[1 - self._turn]

    def guess(self, row: int, col: int) -> dict:
        """Current player fires at one cell of the opponent's board.

        On an off-board or already-tried cell, raises ValueError and leaves the
        turn unchanged (so the caller re-prompts the same player). On a valid
        guess it evaluates the shot homomorphically, records the outcome, and
        then passes the turn -- unless that shot won the game.

        Returns a result dict: attacker name, cell, hit (bool), the attacker's
        running hit count, and whether they have now won.
        """
        attacker, owner = self.current, self.opponent

        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            raise ValueError("Guess is off the board.")
        if (row, col) in attacker.guesses:
            raise ValueError("You have already guessed that cell.")

        # Homomorphic evaluation happens on the OWNER's encrypted board; only the
        # OWNER (who holds the matching secret key) decrypts the single response.
        response = self.evaluator.query(owner.name, row, col)
        hit = read_result(owner.secret_key, response)

        attacker.guesses.add((row, col))
        if hit:
            attacker.hits.add((row, col))

        result = {
            "attacker": attacker.name,
            "cell": (row, col),
            "hit": hit,
            "attacker_hits": len(attacker.hits),
            "won": attacker.won,
        }
        if not attacker.won:
            self._turn = 1 - self._turn  # alternate only while the game continues
        return result


def setup_game(player_a: Player, player_b: Player) -> Game:
    """Encrypt each board under its OWNER's key, register both with a fresh
    Evaluator, and return a ready-to-play Game.
    """
    evaluator = Evaluator()
    for player in (player_a, player_b):
        encrypted = encrypt_board(player.public_key, player.board)
        evaluator.register_board(player.name, player.public_key, encrypted)
    return Game(player_a, player_b, evaluator)
