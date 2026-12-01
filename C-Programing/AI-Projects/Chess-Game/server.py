"""
ChessBrain Lite - Python Server
--------------------------------
The messenger between the browser and the C engine.

- Serves the HTML/CSS frontend
- Validates YOUR moves by asking the C engine (CHECK mode)
- Gets the AI's moves by asking the C engine (BEST mode)
- Applies moves to the board string

Run:  python3 server.py
Then open:  http://localhost:5000
"""

import subprocess
import os
from flask import Flask, request, jsonify, send_from_directory

BASE = os.path.dirname(os.path.abspath(__file__))
# The compiled binary lives in the engine/ folder next to server.py. Use engine.exe on Windows.
ENGINE = os.path.join(BASE, "engine", "engine.exe" if os.name == "nt" else "engine")
DEPTH = "4"  # how many moves ahead the AI thinks (1-6)

START = "rnbqkbnrpppppppp................................PPPPPPPPRNBQKBNR"

app = Flask(__name__, static_folder="static")


def run_engine(*args):
    """Call the C engine and return its stdout line."""
    out = subprocess.run(
        [ENGINE, *args], capture_output=True, text=True, timeout=60
    )
    return out.stdout.strip()


def sq_to_index(square):
    """'e2' -> index 52 (row 6, col 4)"""
    files = "abcdefgh"
    if len(square) != 2 or square[0] not in files or not square[1].isdigit():
        return None
    col = files.index(square[0])
    rank = int(square[1])
    if not 1 <= rank <= 8:
        return None
    return (8 - rank) * 8 + col


def apply_move(board, move):
    """Apply 'e2e4' to a 64-char board string.
    Handles auto-queen promotion AND castling rook jumps."""
    frm = sq_to_index(move[:2])
    to = sq_to_index(move[2:4])
    if frm is None or to is None:
        return None
    b = list(board)
    piece = b[frm]
    if piece == ".":
        return None
    # Auto-promotion to queen
    if piece.upper() == "P" and (to < 8 or to >= 56):
        piece = "Q" if piece.isupper() else "q"
    b[to] = piece
    b[frm] = "."
    # Castling: king moves 2 squares on its back rank -> rook jumps too
    if piece.upper() == "K":
        row = frm // 8
        if frm % 8 == 4 and to // 8 == row and abs((to % 8) - (frm % 8)) == 2:
            if to % 8 == 6:      # king-side: rook h->f
                b[row * 8 + 5] = "R" if piece == "K" else "r"
                b[row * 8 + 7] = "."
            elif to % 8 == 2:    # queen-side: rook a->d
                b[row * 8 + 3] = "R" if piece == "K" else "r"
                b[row * 8 + 0] = "."
    return "".join(b)


@app.route("/")
def index():
    return send_from_directory(os.path.join(BASE, "templates"), "index.html")


@app.route("/api/state", methods=["POST"])
def state():
    """Check whose turn / game status for a given board."""
    data = request.get_json()
    board = data.get("board", START)
    side = data.get("side", "w")
    rights = data.get("rights", "KQkq")
    result = run_engine("BEST", board, side, "1", rights)
    if result == "MATE":
        return jsonify(status="checkmate",
                       message="White is checkmated!" if side == "w"
                               else "Black is checkmated!")
    if result == "STALEMATE":
        return jsonify(status="stalemate", message="Stalemate - draw!")
    return jsonify(status="playing")


@app.route("/api/human", methods=["POST"])
def human_move():
    """Player (white) submits a move. Validate with the C engine."""
    data = request.get_json()
    board = data.get("board", START)
    move = data.get("move", "")  # e.g. "e2e4"
    rights = data.get("rights", "KQkq")

    result = run_engine("CHECK", board, "w", move, rights)
    if result != "OK":
        return jsonify(ok=False, message="Illegal move")

    new_board = apply_move(board, move)
    if new_board is None:
        return jsonify(ok=False, message="Bad move format")

    # Black's status after the human move
    status = run_engine("BEST", new_board, "b", "1", rights)
    if status == "MATE":
        return jsonify(ok=True, board=new_board, status="checkmate",
                       message="You win! Black is checkmated.")
    if status == "STALEMATE":
        return jsonify(ok=True, board=new_board, status="stalemate",
                       message="Stalemate - it's a draw.")
    return jsonify(ok=True, board=new_board, status="playing")


@app.route("/api/ai", methods=["POST"])
def ai_move():
    """Ask the C engine (Minimax) for black's best move."""
    data = request.get_json()
    board = data.get("board")
    depth = str(data.get("depth", DEPTH))
    if depth not in ("1", "2", "3", "4", "5", "6"):
        depth = DEPTH
    rights = data.get("rights", "KQkq")

    result = run_engine("BEST", board, "b", depth, rights)
    if result in ("MATE", "STALEMATE"):
        msg = ("Black is checkmated - you win!" if result == "MATE"
               else "Stalemate - it's a draw.")
        return jsonify(ok=True, board=board, status="over", message=msg)

    new_board = apply_move(board, result)
    if new_board is None:
        return jsonify(ok=False, message="Engine returned a bad move")

    # White's status after the AI move
    status = run_engine("BEST", new_board, "w", "1", rights)
    if status == "MATE":
        return jsonify(ok=True, board=new_board, status="checkmate", move=result,
                       message=f"AI played {result}. You are checkmated - AI wins!")
    if status == "STALEMATE":
        return jsonify(ok=True, board=new_board, status="stalemate", move=result,
                       message=f"AI played {result}. Stalemate - draw.")
    return jsonify(ok=True, board=new_board, status="playing",
                   move=result, message=f"AI played {result}")


if __name__ == "__main__":
    print("ChessBrain Lite running ->  http://localhost:5000")
    app.run(host="0.0.0.0", port=5000, debug=False)