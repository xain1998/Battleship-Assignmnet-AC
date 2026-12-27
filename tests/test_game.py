"""Automated tests for the homomorphic Battleship game.

Covers the categories required by ASSIGNMENT.md:
  * valid and invalid fleet placement (sizes, overlap, out of bounds, touching),
  * hit and miss results,
  * repeated and out-of-bounds guesses (rejected without consuming a turn),
  * turn alternation,
  * the winning condition,
  * at least one test comparing the CRYPTOGRAPHIC result to the equivalent
    PLAINTEXT result (see CryptoTests.test_encrypted_matches_plaintext).

All tests use tiny 512-bit keys for speed. Real play uses 2048-bit keys
(crypto.KEY_BITS); never use 512-bit keys outside tests.
"""

import unittest

from battleship.board import (
    BOARD_SIZE,
    FLEET_SIZES,
    OCCUPIED_CELLS,
    Board,
    InvalidFleet,
    Ship,
    random_fleet,
    validate_fleet,
)
from battleship.crypto import Evaluator, encrypt_board, new_keypair, read_result
from battleship.engine import Player, new_player, setup_game

TEST_KEY_BITS = 512  # tiny keys: tests only


def fixed_fleet() -> list[Ship]:
    """A known, legal fleet laid out in rows 0,2,4,6,8 (16 occupied cells).

    Occupied cells are easy to enumerate, which the hit/win tests rely on.
    """
    return [
        Ship(0, 0, 5, True),
        Ship(2, 0, 4, True),
        Ship(4, 0, 3, True),
        Ship(6, 0, 2, True),
        Ship(8, 0, 2, True),
    ]


# --------------------------------------------------------------------------- #
# Fleet placement
# --------------------------------------------------------------------------- #
class PlacementTests(unittest.TestCase):
    def test_valid_fixed_fleet(self):
        occupied = validate_fleet(fixed_fleet())
        self.assertEqual(len(occupied), OCCUPIED_CELLS)

    def test_random_fleet_is_always_valid(self):
        for _ in range(20):
            board = Board(random_fleet())  # constructor validates
            self.assertEqual(len(board.occupied), OCCUPIED_CELLS)

    def test_wrong_sizes_rejected(self):
        bad = [Ship(0, 0, 5, True), Ship(2, 0, 4, True), Ship(4, 0, 3, True),
               Ship(6, 0, 2, True)]  # only four ships
        with self.assertRaises(InvalidFleet):
            validate_fleet(bad)

    def test_overlap_rejected(self):
        bad = fixed_fleet()
        bad[1] = Ship(0, 0, 4, True)  # sits on top of the size-5 ship
        with self.assertRaises(InvalidFleet):
            validate_fleet(bad)

    def test_out_of_bounds_rejected(self):
        bad = fixed_fleet()
        bad[0] = Ship(0, 7, 5, True)  # columns 7..11 run off a 10-wide board
        with self.assertRaises(InvalidFleet):
            validate_fleet(bad)

    def test_touching_is_allowed(self):
        # Two ships in adjacent rows that touch but do not overlap.
        touching = [
            Ship(0, 0, 5, True),
            Ship(1, 0, 4, True),  # directly below the first ship -- touching
            Ship(4, 0, 3, True),
            Ship(6, 0, 2, True),
            Ship(8, 0, 2, True),
        ]
        occupied = validate_fleet(touching)  # must NOT raise
        self.assertEqual(len(occupied), OCCUPIED_CELLS)


# --------------------------------------------------------------------------- #
# Cryptographic layer
# --------------------------------------------------------------------------- #
class CryptoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pk, cls.sk = new_keypair(TEST_KEY_BITS)

    def test_encrypted_matches_plaintext(self):
        """The crypto result for every cell equals the plaintext board cell."""
        board = Board(fixed_fleet())
        evaluator = Evaluator()
        evaluator.register_board("b", self.pk, encrypt_board(self.pk, board))
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                with self.subTest(cell=(r, c)):
                    response = evaluator.query("b", r, c)
                    crypto_hit = read_result(self.sk, response)
                    self.assertEqual(crypto_hit, board.is_occupied(r, c))

    def test_hit_and_miss(self):
        board = Board(fixed_fleet())
        evaluator = Evaluator()
        evaluator.register_board("b", self.pk, encrypt_board(self.pk, board))
        self.assertTrue(read_result(self.sk, evaluator.query("b", 0, 0)))   # ship
        self.assertFalse(read_result(self.sk, evaluator.query("b", 9, 9)))  # water

    def test_rerandomisation_changes_ciphertext(self):
        """Two responses for the same cell differ as ciphertext but decrypt alike."""
        board = Board(fixed_fleet())
        evaluator = Evaluator()
        evaluator.register_board("b", self.pk, encrypt_board(self.pk, board))
        first = evaluator.query("b", 0, 0)
        second = evaluator.query("b", 0, 0)
        self.assertNotEqual(first.ciphertext(), second.ciphertext())
        self.assertEqual(self.sk.decrypt(first), self.sk.decrypt(second))

    def test_unknown_board_and_bad_coord(self):
        evaluator = Evaluator()
        evaluator.register_board("b", self.pk, encrypt_board(self.pk, Board(fixed_fleet())))
        with self.assertRaises(KeyError):
            evaluator.query("nope", 0, 0)
        with self.assertRaises(ValueError):
            evaluator.query("b", -1, 0)


# --------------------------------------------------------------------------- #
# Game engine: turns, guesses, winning
# --------------------------------------------------------------------------- #
class GameTests(unittest.TestCase):
    def setUp(self):
        self.alice = new_player("Alice", ships=fixed_fleet(), n_length=TEST_KEY_BITS)
        self.bob = new_player("Bob", ships=fixed_fleet(), n_length=TEST_KEY_BITS)
        self.game = setup_game(self.alice, self.bob)

    def test_hit_and_miss_results(self):
        hit = self.game.guess(0, 0)    # Alice hits Bob's size-5 ship
        self.assertTrue(hit["hit"])
        miss = self.game.guess(9, 9)   # Bob misses on Alice's water
        self.assertFalse(miss["hit"])

    def test_out_of_bounds_guess_rejected_without_turn(self):
        before = self.game.current.name
        with self.assertRaises(ValueError):
            self.game.guess(BOARD_SIZE, 0)
        self.assertEqual(self.game.current.name, before)  # same player still up

    def test_repeated_guess_rejected_without_turn(self):
        self.game.guess(5, 5)          # Alice -> turn passes to Bob
        self.game.guess(5, 5)          # Bob (a fresh guesser) -> turn passes to Alice
        self.assertEqual(self.game.current.name, "Alice")
        with self.assertRaises(ValueError):
            self.game.guess(5, 5)      # Alice repeats her own earlier guess
        self.assertEqual(self.game.current.name, "Alice")  # turn NOT consumed

    def test_turn_alternation(self):
        self.assertEqual(self.game.current.name, "Alice")
        self.game.guess(9, 9)
        self.assertEqual(self.game.current.name, "Bob")
        self.game.guess(9, 9)
        self.assertEqual(self.game.current.name, "Alice")

    def test_win_condition(self):
        """Alice sinks Bob's whole fleet; she wins and the turn does not pass."""
        alice_targets = sorted(self.bob.board.occupied)      # 16 cells to win
        bob_waters = sorted(c for c in (
            (r, col) for r in range(BOARD_SIZE) for col in range(BOARD_SIZE))
            if c not in self.alice.board.occupied)           # cells Bob can't win on
        bob_iter = iter(bob_waters)

        ai = 0
        result = {"won": False}
        while not result["won"]:
            if self.game.current.name == "Alice":
                result = self.game.guess(*alice_targets[ai])
                ai += 1
            else:
                self.game.guess(*next(bob_iter))             # guaranteed miss

        self.assertTrue(self.alice.won)
        self.assertEqual(len(self.alice.hits), OCCUPIED_CELLS)
        self.assertFalse(self.bob.won)
        self.assertEqual(self.game.current.name, "Alice")    # winner keeps the turn


if __name__ == "__main__":
    unittest.main()
