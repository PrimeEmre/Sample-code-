
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

char board[3][3];

void init_board(void) {
    for (int r = 0; r < 3; r++)
        for (int c = 0; c < 3; c++)
            board[r][c] = ' ';
}
void print_board(void) {
    printf("\n");
    for (int r = 0; r < 3; r++) {
        printf(" ");
        for (int c = 0; c < 3; c++) {
            char ch = board[r][c];
            if (ch == ' ') {
                printf(" %d ", r * 3 + c + 1);
            } else {
                printf(" %c ", ch);
            }
            if (c < 2) printf("|");
        }
        printf("\n");
        if (r < 2) printf(" ---+---+---\n");
    }
    printf("\n");
}

char check_winner(void) {

    for (int i = 0; i < 3; i++) {
        if (board[i][0] != ' ' &&
            board[i][0] == board[i][1] &&
            board[i][1] == board[i][2])
            return board[i][0];
        if (board[0][i] != ' ' &&
            board[0][i] == board[1][i] &&
            board[1][i] == board[2][i])
            return board[0][i];
    }

    if (board[0][0] != ' ' &&
        board[0][0] == board[1][1] &&
        board[1][1] == board[2][2])
        return board[0][0];
    if (board[0][2] != ' ' &&
        board[0][2] == board[1][1] &&
        board[1][1] == board[2][0])
        return board[0][2];

    for (int r = 0; r < 3; r++)
        for (int c = 0; c < 3; c++)
            if (board[r][c] == ' ')
                return ' ';  

    return 'D';  
}

int minimax(int depth, int is_max) {
    char result = check_winner();

    /* Terminal states */
    if (result == 'O') return 10 - depth;   
    if (result == 'X') return depth - 10;   
    if (result == 'D') return 0;            

    if (is_max) {
        int best = -1000;
        for (int r = 0; r < 3; r++) {
            for (int c = 0; c < 3; c++) {
                if (board[r][c] == ' ') {
                    board[r][c] = 'O';             
                    int score = minimax(depth + 1, 0);
                    board[r][c] = ' ';            
                    if (score > best) best = score;
                }
            }
        }
        return best;
    } else {
        
        int best = 1000;
        for (int r = 0; r < 3; r++) {
            for (int c = 0; c < 3; c++) {
                if (board[r][c] == ' ') {
                    board[r][c] = 'X';             
                    int score = minimax(depth + 1, 1);
                    board[r][c] = ' ';             
                    if (score < best) best = score;
                }
            }
        }
        return best;
    }
}

int find_best_move(void) {
    int best_score = -1000;
    int best_pos = -1;

    for (int r = 0; r < 3; r++) {
        for (int c = 0; c < 3; c++) {
            if (board[r][c] == ' ') {
                board[r][c] = 'O';
                int score = minimax(0, 0); 
                board[r][c] = ' ';

                if (score > best_score) {
                    best_score = score;
                    best_pos = r * 3 + c + 1;  
                }
            }
        }
    }
    return best_pos;
}

int main(void) {
    init_board();
    printf("=== Tic-Tac-Toe vs Minimax AI ===\n");
    printf("You are X. The AI is O. Good luck (you'll need it).\n");


    char current = 'X';

    while (1) {
        print_board();
        char status = check_winner();
        if (status == 'X') { printf(">>> You win! (impossible, did you hack this?)\n"); break; }
        if (status == 'O') { printf(">>> AI wins!\n"); break; }
        if (status == 'D') { printf(">>> It's a draw. Well played.\n"); break; }

        int pos;
        if (current == 'X') {
            printf("Your move (1-9): ");
            if (scanf("%d", &pos) != 1) {
                int ch; while ((ch = getchar()) != '\n' && ch != EOF) {}
                printf("Invalid input, try again.\n");
                continue;
            }
            if (pos < 1 || pos > 9) {
                printf("Pick a number between 1 and 9.\n");
                continue;
            }
            int r = (pos - 1) / 3;
            int c = (pos - 1) % 3;
            if (board[r][c] != ' ') {
                printf("That cell is taken. Try again.\n");
                continue;
            }
            board[r][c] = 'X';
        } else {
            printf("AI is thinking...\n");
            int ai_pos = find_best_move();
            int r = (ai_pos - 1) / 3;
            int c = (ai_pos - 1) % 3;
            board[r][c] = 'O';
            printf("AI played position %d.\n", ai_pos);
        }

        current = (current == 'X') ? 'O' : 'X';
    }

    print_board();
      return 0;

}
