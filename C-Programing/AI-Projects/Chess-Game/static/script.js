/* ============================================
   ChessBrain Lite - browser game logic
   Talks to the Python server, which talks to
   the C engine. Rendering + click handling.
   ============================================ */

// Unicode glyphs for each piece character
const GLYPH = {
  'P': '\u2659', 'N': '\u2658', 'B': '\u2657', 'R': '\u2656', 'Q': '\u2655', 'K': '\u2654',
  'p': '\u265F', 'n': '\u265E', 'b': '\u265D', 'r': '\u265C', 'q': '\u265B', 'k': '\u265A'
};
const FILES = 'abcdefgh';
const START = 'rnbqkbnrpppppppp................................PPPPPPPPRNBQKBNR';

// Game state
let board = START;      // 64-char board string from the server
let selected = -1;      // index of the selected square (-1 = none)
let locked = false;     // true while the AI is thinking
let lastMove = [];      // [fromIdx, toIdx] of the AI's last move
let rights = 'KQkq';    // castling rights still available

const boardEl = document.getElementById('board');
const statusEl = document.getElementById('status');

/* ---------- Rendering ---------- */

function setStatus(msg, cls) {
  statusEl.textContent = msg;
  statusEl.className = cls || '';
}

function render() {
  boardEl.innerHTML = '';
  for (let row = 0; row < 8; row++) {
    for (let col = 0; col < 8; col++) {
      const idx = row * 8 + col;
      const sq = document.createElement('div');
      sq.classList.add('square', (row + col) % 2 === 0 ? 'light' : 'dark');
      if (idx === selected) sq.classList.add('selected');
      if (lastMove.includes(idx)) sq.classList.add('lastmove');

      // coordinate labels on edges
      if (col === 0) {
        const r = document.createElement('span');
        r.className = 'coords rank';
        r.textContent = 8 - row;
        sq.appendChild(r);
      }
      if (row === 7) {
        const f = document.createElement('span');
        f.className = 'coords file';
        f.textContent = FILES[col];
        sq.appendChild(f);
      }

      const p = board[idx];
      if (p !== '.') {
        const span = document.createElement('span');
        span.textContent = GLYPH[p];
        span.className = p === p.toUpperCase() ? 'piece-w' : 'piece-b';
        sq.appendChild(span);
        if (!locked) {
          if (p === p.toUpperCase()) sq.onclick = () => selectPiece(idx);
          else if (selected >= 0) sq.onclick = () => tryMove(selected, idx); // capture
        }
      } else if (selected >= 0 && !locked) {
        sq.onclick = () => tryMove(selected, idx);
      }
      boardEl.appendChild(sq);
    }
  }
}

/* ---------- Helpers ---------- */

function idxToSquare(i) {
  return FILES[i % 8] + (8 - Math.floor(i / 8));
}

/* Update castling rights after a move (from/to square indices).
 * Rights are lost when: the king moves, a rook moves from its
 * starting corner, or a rook is captured on its starting corner. */
function updateRights(from, to) {
  const touch = [from, to];
  if (touch.includes(60)) rights = rights.replace('K', '').replace('Q', ''); // e1: white king
  if (touch.includes(4))  rights = rights.replace('k', '').replace('q', ''); // e8: black king
  if (touch.includes(63)) rights = rights.replace('K', ''); // h1: white king-rook
  if (touch.includes(56)) rights = rights.replace('Q', ''); // a1: white queen-rook
  if (touch.includes(7))  rights = rights.replace('k', ''); // h8: black king-rook
  if (touch.includes(0))  rights = rights.replace('q', ''); // a8: black queen-rook
  if (rights === '') rights = '-';
}

function squareToIdx(square) {
  const col = FILES.indexOf(square[0]);
  const row = 8 - parseInt(square[1], 10);
  return row * 8 + col;
}

async function post(url, body) {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body)
  });
  return res.json();
}

/* ---------- Clocks ---------- */

let timeLeft = { w: 0, b: 0 };  // seconds remaining
let activeSide = null;          // 'w' | 'b' | null (stopped)
let timedGame = false;
let tickHandle = null;
let lastTick = 0;

function fmt(s) {
  s = Math.max(0, Math.floor(s));
  return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
}

function drawClocks() {
  for (const [side, id] of [['w', 'white'], ['b', 'black']]) {
    document.getElementById('time-' + id).textContent = timedGame ? fmt(timeLeft[side]) : '--:--';
    const box = document.getElementById('clock-' + id);
    box.classList.toggle('active', activeSide === side);
    box.classList.toggle('low', timedGame && timeLeft[side] <= 10);
  }
}

function stopClock() {
  clearInterval(tickHandle);
  tickHandle = null;
  activeSide = null;
  drawClocks();
}

function startClock(side) {
  if (!timedGame) return;
  // Settle time used by the side that was running, so fast AI replies
  // (shorter than one 200ms tick) are still charged to its clock.
  if (activeSide) {
    const now = Date.now();
    timeLeft[activeSide] = Math.max(0, timeLeft[activeSide] - (now - lastTick) / 1000);
  }
  activeSide = side;
  lastTick = Date.now();
  if (!tickHandle) tickHandle = setInterval(tick, 200);
  drawClocks();
}

function tick() {
  const now = Date.now();
  timeLeft[activeSide] -= (now - lastTick) / 1000;
  lastTick = now;
  if (timeLeft[activeSide] <= 0) {
    timeLeft[activeSide] = 0;
    const loser = activeSide;
    stopClock();
    locked = true;
    gameOver = true;
    selected = -1;
    setStatus(loser === 'w' ? 'Time out! You lose on time.' : 'AI ran out of time. You win!',
              loser === 'w' ? 'loss' : 'win');
    render();
    return;
  }
  drawClocks();
}

function resetClocks() {
  stopClock();
  const mins = parseInt(document.getElementById('timeControl').value, 10);
  timedGame = mins > 0;
  timeLeft = { w: mins * 60, b: mins * 60 };
  drawClocks();
}

/* ---------- Board theme ---------- */

const themeEl = document.getElementById('theme');
function applyTheme() {
  boardEl.className = 'theme-' + themeEl.value;
  try { localStorage.setItem('cb-theme', themeEl.value); } catch (e) {}
}
themeEl.onchange = applyTheme;
try {
  const saved = localStorage.getItem('cb-theme');
  if (saved) themeEl.value = saved;
} catch (e) {}
document.getElementById('timeControl').onchange = () => document.getElementById('newGame').click();

/* ---------- Interaction ---------- */

let gameOver = false;

function selectPiece(idx) {
  selected = (selected === idx) ? -1 : idx;
  if (!tickHandle && timedGame && !gameOver) startClock('w'); // white's clock starts on first click
  render();
}

async function tryMove(from, to) {
  if (locked || gameOver) return;
  const move = idxToSquare(from) + idxToSquare(to);
  selected = -1;
  locked = true;
  setStatus('Checking move...', 'think');

  // The C engine validates the move via the Python server
  const data = await post('/api/human', { board: board, move: move, rights: rights });
  if (gameOver) return;
  if (!data.ok) {
    locked = false;
    setStatus('Illegal move: ' + move + '. Try again.', 'loss');
    render();
    return;
  }

  updateRights(from, to);
  board = data.board;
  lastMove = [from, to];
  locked = false;
  render();

  if (data.status === 'checkmate' || data.status === 'stalemate') {
    setStatus(data.message, 'win'); locked = true; gameOver = true; stopClock(); return;
  }

  await aiTurn();
}

async function aiTurn() {
  locked = true;
  startClock('b');
  setStatus('AI is thinking (Minimax in C)...', 'think');
  render();

  const depth = document.getElementById('depth').value;
  const t0 = Date.now();
  const data = await post('/api/ai', { board: board, depth: depth, rights: rights });
  // The engine answers almost instantly, so pretend to "think" for a
  // human-like time (longer at higher strength) so the AI clock really runs.
  const minThink = (1000 + Math.random() * 1500) * (0.6 + 0.4 * depth);
  const wait = minThink - (Date.now() - t0);
  if (wait > 0) await new Promise(r => setTimeout(r, wait));
  if (gameOver) return;
  locked = false;

  if (!data.ok) { stopClock(); setStatus(data.message || 'Engine error', 'loss'); return; }
  if (timedGame && activeSide === 'b') tick(); // charge the AI's thinking time immediately
  if (gameOver) return;

  if (data.move) {
    const from = squareToIdx(data.move.slice(0, 2));
    const to = squareToIdx(data.move.slice(2, 4));
    lastMove = [from, to];
    updateRights(from, to);
  }
  board = data.board;
  render();

  if (data.status === 'checkmate' || data.status === 'over') {
    setStatus(data.message, 'loss'); gameOver = true; locked = true; stopClock();
  } else if (data.status === 'stalemate') {
    setStatus(data.message, 'win'); gameOver = true; locked = true; stopClock();
  } else {
    setStatus('AI played ' + (data.move || '') + '. Your turn.');
    startClock('w');
  }
}

/* ---------- New game ---------- */

document.getElementById('newGame').onclick = () => {
  board = START;
  selected = -1;
  locked = false;
  lastMove = [];
  rights = 'KQkq';
  gameOver = false;
  resetClocks();
  setStatus('New game. You are White - your move.');
  render();
};

applyTheme();
resetClocks();
render();
setStatus('You are White. Click a piece to start.');