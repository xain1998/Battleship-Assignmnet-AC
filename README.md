# Homomorphic Battleship (two-player)

A playable, two-player Battleship game in which each board is stored **encrypted
with the Paillier homomorphic cryptosystem**. A shot is evaluated on the
encrypted board and reveals only **HIT** or **MISS** — never the opponent's
layout, ship distances, keys or masks.

This extends the one-ship classroom demo into the full assignment: a 10×10
board, a five-ship fleet, alternating turns, guess validation, and a win
condition, with the privacy model documented below.

## Fleet and rules

- Each player has a 10×10 board with five ships of sizes **5, 4, 3, 2, 2**
  (16 occupied cells). This is the assignment fleet, not the commercial fleet.
- Ships are straight, horizontal or vertical, fully in bounds, and may not
  overlap. **Touching ships are allowed.**
- Players alternate turns, one guess each. A guess returns only HIT or MISS.
  Invalid, off-board or repeated guesses are rejected **without consuming a
  turn**.
- A player wins the moment they have hit all 16 of the opponent's occupied
  cells.

## Install and run

Python 3.10+ and [uv](https://docs.astral.sh/uv/):

```sh
uv sync
uv run play.py                                   # play a two-player hotseat game (console)
uv run python play_gui.py                        # play the same game with a window (tkinter)
uv run python -m unittest discover -s tests      # run the test suite
uv run python demo_transcript.py                 # print the example transcript
```

Or with a plain virtual environment:

```sh
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install phe==1.5.0
python play.py
python -m unittest discover -s tests
```

Key generation and the per-cell encryption take a few seconds at the default
2048-bit key size.

Coordinates are a column letter then a row number, e.g. `C4` = column C, row 4.

## Code layout

| File | Responsibility |
|------|----------------|
| `battleship/board.py` | Plaintext board, ships, fleet-placement validation, random placement |
| `battleship/crypto.py` | Paillier encryption of a board, and the `Evaluator` that answers one guess on ciphertext |
| `battleship/engine.py` | `Player`, and the `Game` that runs turns, tracks hits and detects the win |
| `battleship/cli.py` | Console hotseat interface (never prints boards, ciphertexts or keys) |
| `battleship/gui.py` | Optional tkinter hotseat GUI: a thin front end that calls the same engine and obeys the same privacy rule (never shows the opponent's board, ciphertext or keys) |
| `tests/test_game.py` | Placement, hit/miss, repeat/out-of-bounds, turn alternation, win, and a crypto-vs-plaintext check |
| `demo_transcript.py` | Reproducible example game (seeded) → `TRANSCRIPT.md` |

## Design and protocol

The board is a 10×10 grid of bits: **1** where a ship sits, **0** for water.

Each player:

1. generates their **own** Paillier keypair;
2. encrypts their board cell by cell — `Enc(1)` on ships, `Enc(0)` on water —
   **under their own public key**;
3. hands the 100-cell ciphertext grid (plus their public key) to the
   **Evaluator**.

To resolve a shot at cell `(r, c)` against a board:

1. the attacker announces the coordinate (public, as in normal Battleship);
2. the **Evaluator** selects that one ciphertext and **re-randomises** it
   homomorphically — `Enc(b) + Enc(0) = Enc(b)` with fresh randomness — and
   returns it;
3. the **board owner** decrypts that single refreshed ciphertext with their
   secret key and announces only HIT (`1`) or MISS (`0`).

Resolving a shot therefore decrypts **exactly one cell**, never the whole board,
and the evaluator does its work entirely on ciphertext.

### Homomorphic operation used

Paillier is additively homomorphic. The only operation needed here is
**ciphertext re-randomisation** (adding a fresh encryption of zero), which
refreshes a ciphertext without changing its plaintext. Because each cell is a
single bit, the decrypted value *is* the HIT/MISS answer, so no distance
masking is required (unlike the one-ship starter, which encoded a position as an
integer and had to blind the numeric difference).

## Trust model (who holds / sees what)

| Party | Holds | Learns |
|-------|-------|--------|
| **Board owner** | their board (plaintext) + their own keypair | their own board (already theirs); the coordinates fired at them; the HIT/MISS they announce |
| **Attacker** | their own board + keypair | only HIT/MISS for the cells they fire at — i.e. normal Battleship information |
| **Evaluator** | both public keys + both encrypted boards | the guessed coordinates only; **never** a secret key or any plaintext board |

Assumptions:

- **Honest-but-curious, non-colluding** parties. The evaluator follows the
  protocol but may inspect what it holds (it holds no keys and no plaintext, so
  it learns nothing about a board). The board owner answers truthfully.
- Keys are per player; **no party ever holds a key to a board it does not own**,
  so no party can decrypt a board it is attacking.
- The evaluator releases **one cell per valid guess** and never a whole
  ciphertext grid.

### Alternative key model (and why this one)

The one-ship starter used the opposite arrangement: the *guesser* held the key
and the evaluator blinded the numeric difference so the guesser learned only
hit/miss. That is elegant for a single encoded position, but for a 100-cell
bitmap it would let a guesser who ever obtained the full ciphertext grid decrypt
the entire enemy board. The owner-holds-key model above avoids giving any key to
an attacker, and gives the encryption a clear purpose: an **untrusted evaluator
can store and serve a board without ever learning it**. The assignment permits
either model as long as it is documented; this is the one implemented here.

## Limitations

- **Not a security boundary.** All roles run in one process for demonstration.
  Inspecting process memory or editing the program bypasses the separation.
- **No adversarial security.** No protection against a malicious evaluator or
  player, no authenticated transport, and no proof of valid ship placement
  (a dishonest owner could lie about a result). Adversarial hardening was the
  assignment's optional extra credit and is not attempted.
- **Networking is out of scope.** If these roles were split across a network,
  each board/evaluator would need to be a separate authenticated service; the
  single-process simulation is explicitly not that.
- Unrestricted guessing eventually reveals a board, exactly as the game intends.

## Tests

`tests/test_game.py` covers valid/invalid fleet placement (sizes, overlap,
out-of-bounds, touching-allowed), hit and miss results, repeated and
out-of-bounds guesses (rejected without consuming a turn), turn alternation, and
the win condition. `CryptoTests.test_encrypted_matches_plaintext` compares the
cryptographic result for **every cell** against the plaintext board — the
required crypto-vs-plaintext check. Tests use 512-bit keys for speed; real play
uses 2048-bit keys.

## Example game

See [`TRANSCRIPT.md`](TRANSCRIPT.md) for a full seeded game showing both players
taking turns and a winner, with no board, ciphertext or key revealed.
