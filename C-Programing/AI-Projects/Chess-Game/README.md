# ChessBrain Lite

Play chess in your browser against an AI written in **C**. The engine uses minimax search with alpha-beta pruning. A small **Python / Flask** server connects the browser to the engine.

Everything runs locally. There are no external APIs, accounts or API keys.

Blog post: [How to Make AI Projects in C](https://blog.emreguzel.ca/2026/11/27/how-to-make-ai-projects-in-c/), which builds this project step by step (Project 5). Original repository: [PrimeEmre/Chess-Game](https://github.com/PrimeEmre/Chess-Game).

## Features

- Full legal-move validation by the C engine (checks, pins, castling)
- Minimax with alpha-beta pruning, five strength levels in the page (Easy to Extreme = search depth 1 to 5)
- Checkmate and stalemate detection
- Castling with automatic castling-rights tracking
- Automatic pawn promotion to queen
- Highlighted selected piece and last move
- Game clocks (No limit, 1, 3 or 5 minutes) and a theme selector

## Architecture

```
Browser (HTML/CSS/JS)  --JSON-->  Flask server (server.py)  --command line-->  C engine
```

1. The browser sends the board and a move to the Flask server.
2. The server asks the engine to validate the move (`CHECK`) or find a reply (`BEST`).
3. The server applies the move, checks whether the game is over, and returns the new board.

## Project structure

```
Chess-Game/
├── engine/engine.c          C engine: move generation, search, validation
├── server.py                Flask server between the browser and the engine
├── static/                  script.js, style.css
└── templates/index.html     Page markup
```

## Requirements

- A C compiler (`gcc`)
- Python 3 with Flask: `pip install flask`

Tested with GCC 16.1 and Python 3.14 on Windows.

## Getting started

Run these from inside the `Chess-Game` folder.

```sh
# 1. Build the engine
gcc -O2 -Wall -Wextra -o engine/engine.exe engine/engine.c    # Windows
gcc -O2 -Wall -Wextra -o engine/engine engine/engine.c        # Linux / macOS

# 2. Start the server
python server.py

# 3. Open http://localhost:5000
```

You play White. Click a piece, then click its destination. To castle, move the king two squares (e1 to g1 or e1 to c1).

The server looks for `engine/engine.exe` on Windows and `engine/engine` everywhere else.

## Engine command line

The engine can be used on its own:

```
engine BEST  <board64> <side> [depth] [rights]    ->  best move, for example e7e5
engine CHECK <board64> <side> <move>  [rights]    ->  OK or ILLEGAL
```

| Argument | Description |
|---|---|
| `board64` | 64 characters, rank 8 first. `.` is an empty square, uppercase is White, lowercase is Black. |
| `side` | `w` or `b` |
| `depth` | Search depth, 1 to 6 (default 3). The server defaults to 4 when the page does not send one. |
| `rights` | Castling rights, for example `KQkq` (the default). Leave a letter out to forbid that castling. |

If the side to move has no legal moves, `BEST` prints `MATE` or `STALEMATE`. A board that is not 64 characters prints `BOARD-ERROR`.

Depth 6 is slow. In a test after 1.e4 on one PC, depths 1 to 5 answered in well under a second, and depth 6 took about four seconds.

## Tests

The tests live in this copy of the project (not in the original repository). They build the engine into a private temporary folder, so nothing in your project changes.

```
pip install -r requirements-dev.txt
playwright install chromium
pytest
```

| Test | The bug it guards against |
|---|---|
| wrong or relative engine path | `POST /api/human` answers 500 |
| folder called `statics` instead of `static` | the page loads, but its CSS and JavaScript answer 404 |
| every `static/...` link in the page is served | a renamed or missing asset |
| a capture in a real browser (the AI reply is scripted) | clicking a piece and then an enemy piece must capture |

`gcc` is required. Without Playwright, the browser test is skipped.

## Limitations

- No en passant
- Pawns always promote to a queen
- No draw detection other than stalemate (no repetition or 50-move rule)
- You always play White

## License

No license specified yet.
