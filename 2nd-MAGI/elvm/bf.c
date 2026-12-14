int getchar(void);
int putchar(int c);

int n, mp, pc;
int mem[2048];
int prog[2048];

int main(void) {
    int c, d;
    for (;;) {
        c = getchar();
        if (c == -1 || c == '!') break;
        if (c == '+' || c == '-' || c == '<' || c == '>' || c == '.' ||
            c == ',' || c == '[' || c == ']')
            prog[n++] = c;
    }
    for (pc = 0; pc < n; pc++) {
        c = prog[pc];
        if (c == '+') {
            if (mem[mp] == 255)
                mem[mp] = 0;
            else
                mem[mp]++;
        } else if (c == '-') {
            if (mem[mp] == 0)
                mem[mp] = 255;
            else
                mem[mp]--;
        } else if (c == '>') {
            mp++;
        } else if (c == '<') {
            mp--;
        } else if (c == '.') {
            putchar(mem[mp]);
        } else if (c == ',') {
            c = getchar();
            mem[mp] = c == -1 ? 0 : c;
        } else if (c == '[') {
            if (mem[mp] == 0) {
                for (d = 1; d > 0;) {
                    c = prog[++pc];
                    if (c == '[')
                        d++;
                    else if (c == ']')
                        d--;
                }
            }
        } else if (mem[mp] != 0) {
            for (d = 1; d > 0;) {
                c = prog[--pc];
                if (c == ']')
                    d++;
                else if (c == '[')
                    d--;
            }
        }
    }
    return 0;
}
