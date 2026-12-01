/*
 * ChessBrain Lite - C Chess Engine
 * ---------------------------------
 * The AI brain. Called from Python.
 *
 * Usage:
 *   ./engine BEST  <board64> <side> [depth] [rights]   -> prints best move e2e4
 *   ./engine CHECK <board64> <side> <move>  [rights]   -> prints OK or ILLEGAL
 *   If the side to move has no legal moves, prints MATE or STALEMATE.
 *
 * board64: 64 chars, row 0 = rank 8 (top), '.' = empty.
 *          Uppercase = White, lowercase = Black.
 * side:    'w' or 'b'
 * move:    e.g. e2e4
 * depth:   search depth 1-6 (default 3)
 * rights:  castling rights, e.g. KQkq (the default)
 *
 * Simplifications (Lite version): no en passant,
 * pawns auto-promote to queen.
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>

typedef struct { int from, to; } Move;

static int is_attacked(const char *b, int sq, int byWhite);
static int king_pos(const char *b, char upperKing) {
    for (int i = 0; i < 64; i++) if (b[i] == upperKing) return i;
    return -1;
}

/* Is square sq attacked by any piece of the given color? */
static int is_attacked(const char *b, int sq, int byWhite) {
    int r = sq / 8, c = sq % 8;

    /* Pawns: white attacks upward (toward row 0) */
    int pr = byWhite ? r + 1 : r - 1;
    char pawn = byWhite ? 'P' : 'p';
    if (pr >= 0 && pr < 8) {
        if (c > 0 && b[pr * 8 + c - 1] == pawn) return 1;
        if (c < 7 && b[pr * 8 + c + 1] == pawn) return 1;
    }
    /* Knights */
    static const int kn[8][2] = {{1,2},{2,1},{2,-1},{1,-2},{-1,-2},{-2,-1},{-2,1},{-1,2}};
    char knight = byWhite ? 'N' : 'n';
    for (int i = 0; i < 8; i++) {
        int rr = r + kn[i][0], cc = c + kn[i][1];
        if (rr >= 0 && rr < 8 && cc >= 0 && cc < 8 && b[rr * 8 + cc] == knight) return 1;
    }
    /* King */
    char king = byWhite ? 'K' : 'k';
    for (int dr = -1; dr <= 1; dr++)
        for (int dc = -1; dc <= 1; dc++) {
            if (!dr && !dc) continue;
            int rr = r + dr, cc = c + dc;
            if (rr >= 0 && rr < 8 && cc >= 0 && cc < 8 && b[rr * 8 + cc] == king) return 1;
        }
    /* Sliding pieces */
    static const int diag[4][2] = {{1,1},{1,-1},{-1,1},{-1,-1}};
    static const int straight[4][2] = {{1,0},{-1,0},{0,1},{0,-1}};
    char bq[2] = { byWhite ? 'B' : 'b', byWhite ? 'Q' : 'q' };
    char rq[2] = { byWhite ? 'R' : 'r', byWhite ? 'Q' : 'q' };
    for (int i = 0; i < 4; i++) {
        int rr = r + diag[i][0], cc = c + diag[i][1];
        while (rr >= 0 && rr < 8 && cc >= 0 && cc < 8) {
            char p = b[rr * 8 + cc];
            if (p != '.') {
                if (p == bq[0] || p == bq[1]) return 1;
                break;
            }
            rr += diag[i][0]; cc += diag[i][1];
        }
        rr = r + straight[i][0]; cc = c + straight[i][1];
        while (rr >= 0 && rr < 8 && cc >= 0 && cc < 8) {
            char p = b[rr * 8 + cc];
            if (p != '.') {
                if (p == rq[0] || p == rq[1]) return 1;
                break;
            }
            rr += straight[i][0]; cc += straight[i][1];
        }
    }
    return 0;
}

/* Generate pseudo-legal moves. rights = castling flags, subset of "KQkq". */
static int gen_pseudo(const char *b, int white, Move *list, const char *rights) {
    int n = 0;
    for (int sq = 0; sq < 64; sq++) {
        char p = b[sq];
        if (p == '.') continue;
        int pwhite = isupper((unsigned char)p) ? 1 : 0;
        if (pwhite != white) continue;
        int r = sq / 8, c = sq % 8;
        char lower = tolower((unsigned char)p);

        if (lower == 'p') {
            int dir = white ? -1 : 1;
            int start = white ? 6 : 1;
            int rr = r + dir;
            if (rr >= 0 && rr < 8 && b[rr * 8 + c] == '.') {
                list[n++] = (Move){sq, rr * 8 + c};
                if (r == start && b[(r + 2 * dir) * 8 + c] == '.')
                    list[n++] = (Move){sq, (r + 2 * dir) * 8 + c};
            }
            for (int dc = -1; dc <= 1; dc += 2) {
                int cc = c + dc;
                if (cc < 0 || cc > 7 || rr < 0 || rr > 7) continue;
                char t = b[rr * 8 + cc];
                if (t != '.' && (isupper((unsigned char)t) ? 1 : 0) != white)
                    list[n++] = (Move){sq, rr * 8 + cc};
            }
        } else if (lower == 'n') {
            static const int kn[8][2] = {{1,2},{2,1},{2,-1},{1,-2},{-1,-2},{-2,-1},{-2,1},{-1,2}};
            for (int i = 0; i < 8; i++) {
                int rr = r + kn[i][0], cc = c + kn[i][1];
                if (rr < 0 || rr > 7 || cc < 0 || cc > 7) continue;
                char t = b[rr * 8 + cc];
                if (t == '.' || (isupper((unsigned char)t) ? 1 : 0) != white)
                    list[n++] = (Move){sq, rr * 8 + cc};
            }
        } else if (lower == 'k') {
            for (int dr = -1; dr <= 1; dr++)
                for (int dc = -1; dc <= 1; dc++) {
                    if (!dr && !dc) continue;
                    int rr = r + dr, cc = c + dc;
                    if (rr < 0 || rr > 7 || cc < 0 || cc > 7) continue;
                    char t = b[rr * 8 + cc];
                    if (t == '.' || (isupper((unsigned char)t) ? 1 : 0) != white)
                        list[n++] = (Move){sq, rr * 8 + cc};
                }
            /* Castling moves (validated fully by gen_legal's check filter) */
            if (white && sq == 60) {
                if (strchr(rights, 'K') && b[63] == 'R' &&
                    b[61] == '.' && b[62] == '.' &&
                    !is_attacked(b, 60, 0) && !is_attacked(b, 61, 0) &&
                    !is_attacked(b, 62, 0))
                    list[n++] = (Move){60, 62};               /* O-O   */
                if (strchr(rights, 'Q') && b[56] == 'R' &&
                    b[57] == '.' && b[58] == '.' && b[59] == '.' &&
                    !is_attacked(b, 60, 0) && !is_attacked(b, 59, 0) &&
                    !is_attacked(b, 58, 0))
                    list[n++] = (Move){60, 58};               /* O-O-O */
            }
            if (!white && sq == 4) {
                if (strchr(rights, 'k') && b[7] == 'r' &&
                    b[5] == '.' && b[6] == '.' &&
                    !is_attacked(b, 4, 1) && !is_attacked(b, 5, 1) &&
                    !is_attacked(b, 6, 1))
                    list[n++] = (Move){4, 6};                 /* O-O   */
                if (strchr(rights, 'q') && b[0] == 'r' &&
                    b[1] == '.' && b[2] == '.' && b[3] == '.' &&
                    !is_attacked(b, 4, 1) && !is_attacked(b, 3, 1) &&
                    !is_attacked(b, 2, 1))
                    list[n++] = (Move){4, 2};                 /* O-O-O */
            }
        } else {
            static const int diag[4][2] = {{1,1},{1,-1},{-1,1},{-1,-1}};
            static const int straight[4][2] = {{1,0},{-1,0},{0,1},{0,-1}};
            int dirs[8][2]; int nd = 0;
            if (lower == 'b' || lower == 'q')
                for (int i = 0; i < 4; i++) { dirs[nd][0]=diag[i][0]; dirs[nd][1]=diag[i][1]; nd++; }
            if (lower == 'r' || lower == 'q')
                for (int i = 0; i < 4; i++) { dirs[nd][0]=straight[i][0]; dirs[nd][1]=straight[i][1]; nd++; }
            for (int i = 0; i < nd; i++) {
                int rr = r + dirs[i][0], cc = c + dirs[i][1];
                while (rr >= 0 && rr < 8 && cc >= 0 && cc < 8) {
                    char t = b[rr * 8 + cc];
                    if (t == '.') list[n++] = (Move){sq, rr * 8 + cc};
                    else {
                        if ((isupper((unsigned char)t) ? 1 : 0) != white) list[n++] = (Move){sq, rr * 8 + cc};
                        break;
                    }
                    rr += dirs[i][0]; cc += dirs[i][1];
                }
            }
        }
    }
    return n;
}

/* Apply a move (mutates b). Auto-queen promotion. Handles castling:
 * a king moving 2 squares horizontally also moves the rook. */
static void apply_move(char *b, Move m) {
    char p = b[m.from];
    if (tolower((unsigned char)p) == 'p' && (m.to / 8 == 0 || m.to / 8 == 7))
        p = isupper((unsigned char)p) ? 'Q' : 'q';
    b[m.to] = p;
    b[m.from] = '.';
    /* Castling: white king e1(60)->g1(62) or c1(58); black king e8(4)->g8(6) or c8(2) */
    if (p == 'K' && m.from == 60) {
        if (m.to == 62) { b[61] = 'R'; b[63] = '.'; }   /* O-O   */
        if (m.to == 58) { b[59] = 'R'; b[56] = '.'; }   /* O-O-O */
    }
    if (p == 'k' && m.from == 4) {
        if (m.to == 6)  { b[5] = 'r'; b[7] = '.'; }     /* O-O   */
        if (m.to == 2)  { b[3] = 'r'; b[0] = '.'; }     /* O-O-O */
    }
}

static int in_check(const char *b, int white) {
    int kp = king_pos(b, white ? 'K' : 'k');
    if (kp < 0) return 0;
    return is_attacked(b, kp, !white);
}

/* Generate fully legal moves */
static int gen_legal(const char *b, int white, Move *list, const char *rights) {
    Move pseudo[256];
    int n = gen_pseudo(b, white, pseudo, rights), m = 0;
    for (int i = 0; i < n; i++) {
        char tmp[64];
        memcpy(tmp, b, 64);
        apply_move(tmp, pseudo[i]);
        if (!in_check(tmp, white)) list[m++] = pseudo[i];
    }
    return m;
}

/* ---- Evaluation: material + small center bonus ---- */
static int piece_value(char p) {
    switch (tolower((unsigned char)p)) {
        case 'p': return 100;
        case 'n': return 320;
        case 'b': return 330;
        case 'r': return 500;
        case 'q': return 900;
        default:  return 0;
    }
}
static int center_bonus(int sq) {
    int r = sq / 8, c = sq % 8;
    int dr = (r < 4) ? 3 - r : r - 4;
    int dc = (c < 4) ? 3 - c : c - 4;
    int d = dr > dc ? dr : dc;
    return (3 - d) * 6;
}
static int eval_board(const char *b) {
    int s = 0;
    for (int i = 0; i < 64; i++) {
        char p = b[i];
        if (p == '.') continue;
        int v = piece_value(p);
        if (tolower((unsigned char)p) != 'p') v += center_bonus(i);
        s += isupper((unsigned char)p) ? v : -v;
    }
    return s;
}

/* ---- Negamax with alpha-beta pruning ---- */
static int search(char *b, int white, int depth, int alpha, int beta, const char *rights) {
    if (depth == 0) return white ? eval_board(b) : -eval_board(b);

    Move list[256];
    int n = gen_legal(b, white, list, rights);
    if (n == 0) return in_check(b, white) ? -100000 - depth : 0;

    int best = -200000;
    for (int i = 0; i < n; i++) {
        char tmp[64];
        memcpy(tmp, b, 64);
        apply_move(tmp, list[i]);
        int score = -search(tmp, !white, depth - 1, -beta, -alpha, rights);
        if (score > best) best = score;
        if (best > alpha) alpha = best;
        if (alpha >= beta) break;
    }
    return best;
}

static void move_str(Move m, char *out) {
    sprintf(out, "%c%d%c%d", 'a' + (m.from % 8), 8 - m.from / 8,
                             'a' + (m.to % 8), 8 - m.to / 8);
}
static int parse_square(const char *s) {
    if (strlen(s) < 2) return -1;
    int c = tolower((unsigned char)s[0]) - 'a';
    int r = s[1] - '1';
    if (c < 0 || c > 7 || r < 0 || r > 7) return -1;
    return (7 - r) * 8 + c; /* rank 1 -> row 7 */
}

int main(int argc, char *argv[]) {
    if (argc < 4) { printf("USAGE-ERROR\n"); return 1; }
    const char *mode = argv[1];
    const char *board_s = argv[2];
    int white = (argv[3][0] == 'w');
    int depth = (argc >= 5) ? atoi(argv[4]) : 3;
    if (depth < 1) depth = 1;
    if (depth > 6) depth = 6;

    char b[65];
    if (strlen(board_s) != 64) { printf("BOARD-ERROR\n"); return 1; }
    memcpy(b, board_s, 64); b[64] = 0;

    if (strcmp(mode, "CHECK") == 0 && argc >= 5) {
        int from = parse_square(argv[4]);
        int to = parse_square(argv[4] + 2);
        const char *rights = (argc >= 6) ? argv[5] : "KQkq";
        if (from < 0 || to < 0) { printf("ILLEGAL\n"); return 0; }
        Move list[256];
        int n = gen_legal(b, white, list, rights);
        for (int i = 0; i < n; i++)
            if (list[i].from == from && list[i].to == to) { printf("OK\n"); return 0; }
        printf("ILLEGAL\n");
        return 0;
    }

    /* BEST mode */
    const char *rights = (argc >= 6) ? argv[5] : "KQkq";
    Move list[256];
    int n = gen_legal(b, white, list, rights);
    if (n == 0) {
        printf(in_check(b, white) ? "MATE\n" : "STALEMATE\n");
        return 0;
    }
    int bestIdx = 0, bestScore = -200000;
    for (int i = 0; i < n; i++) {
        char tmp[64];
        memcpy(tmp, b, 64);
        apply_move(tmp, list[i]);
        int score = -search(tmp, !white, depth - 1, -200000, 200000, rights);
        if (score > bestScore) { bestScore = score; bestIdx = i; }
    }
    char out[16];
    move_str(list[bestIdx], out);
    printf("%s\n", out);
    return 0;
}
