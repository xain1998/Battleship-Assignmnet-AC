"""Homomorphic-encryption layer: store a board encrypted and answer a single
guess without ever decrypting the whole board.

TRUST MODEL (the full discussion is in README.md -- read it before a viva):

  * Each player owns their board and their OWN Paillier keypair.
  * A player encrypts their board cell by cell as Enc(0) / Enc(1) under their own
    PUBLIC key, and hands the resulting ciphertext grid to the Evaluator.
  * The Evaluator is an honest-but-curious third party -- think of it as an
    untrusted storage/compute server. It holds ciphertexts and public keys ONLY.
    It never holds a secret key and never sees a plaintext board. To answer a
    guess it selects the one queried cell and RE-RANDOMISES it homomorphically by
    adding an encryption of zero. Enc(b) + Enc(0) = Enc(b) with fresh randomness:
    a genuine homomorphic operation that refreshes the ciphertext so that
    repeated or related responses cannot be linked by an eavesdropper.
  * The board owner decrypts that single refreshed ciphertext with their secret
    key and announces only HIT or MISS. Determining a result therefore decrypts
    exactly one cell -- never the whole board.

WHY 0/1 PER CELL (and not the teaching demo's distance-blinding trick)?
The decrypted value of a cell IS the hit/miss bit, so there is no numeric
distance to leak and no need for the unit-multiplication masking the one-ship
demo used. Semantic security of Paillier hides the bit while it is encrypted;
re-randomisation is kept purely as ciphertext hygiene. See README.md for how
this relates to the starter's key-ownership model.
"""

from __future__ import annotations

from phe import paillier

from .board import BOARD_SIZE, Board

# Per-cell semantic security. 2048 bits is a reasonable default; raise it for
# more margin. Tests and the demo transcript pass a much smaller size purely for
# speed -- never do that in a real deployment.
KEY_BITS = 2048


def new_keypair(n_length: int = KEY_BITS):
    """Generate a Paillier (public_key, private_key) pair."""
    return paillier.generate_paillier_keypair(n_length=n_length)


def encrypt_board(public_key, board: Board) -> list[list]:
    """Encrypt a board into a 10x10 grid of EncryptedNumbers.

    Enc(1) marks a ship cell, Enc(0) an empty cell, all under `public_key` (which
    belongs to the board's owner). phe's encryption is randomised, so two Enc(0)
    cells are indistinguishable from each other and from Enc(1).
    """
    grid = board.bit_grid()
    return [
        [public_key.encrypt(grid[r][c]) for c in range(BOARD_SIZE)]
        for r in range(BOARD_SIZE)
    ]


class Evaluator:
    """Honest-but-curious store/compute service: public keys + ciphertexts only.

    It never holds a secret key and never sees a plaintext board. In a real
    deployment each board would live behind a separate network service reachable
    only over an authenticated channel. Here every role shares one Python process
    for demonstration, so inspecting process memory or editing the program
    defeats the role separation -- the same honest caveat the teaching demo makes.
    """

    def __init__(self):
        # board_id -> (public_key, encrypted 10x10 grid)
        self._boards: dict[str, tuple[object, list[list]]] = {}

    def register_board(self, board_id: str, public_key, encrypted_grid: list[list]) -> None:
        self._boards[board_id] = (public_key, encrypted_grid)

    def query(self, board_id: str, row: int, col: int):
        """Return a FRESH ciphertext of just the one queried cell of `board_id`.

        Raises KeyError for an unknown board and ValueError for an off-board
        coordinate. The evaluator exposes exactly one cell per call: it must never
        hand out a board's whole ciphertext grid, so that no single party can
        collect enough to reconstruct a board beyond the cells that have actually
        been guessed.
        """
        if board_id not in self._boards:
            raise KeyError(f"No board registered as {board_id!r}.")
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            raise ValueError("Coordinate is off the board.")
        public_key, grid = self._boards[board_id]
        cell = grid[row][col]
        # Homomorphic re-randomisation: Enc(b) + Enc(0) = Enc(b) with fresh noise.
        return cell + public_key.encrypt(0)


def read_result(secret_key, response) -> bool:
    """Owner decrypts one refreshed cell and maps it to a boolean hit.

    Returns True for a hit (a ship sits on the cell), False for a miss. The caller
    announces only this boolean; the numeric plaintext never leaves this function.
    """
    return secret_key.decrypt(response) == 1
