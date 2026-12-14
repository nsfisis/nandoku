int getchar(void);
int putchar(int c);

#define PROG 16384
#define STACK 1024
#define INPUT 4096

/* the two alphabets, in opcode order OUT ONE DUP ROT POP IN JZ SUB */
char* ALPHABET_M = ".+=@_,?-";
char* ALPHABET_B = ";*&%^$!~";

/* m ^ b for 3-bit m and b (8cc has no cheap xor) */
int xor_table[64] = {
    0, 1, 2, 3, 4, 5, 6, 7, 1, 0, 3, 2, 5, 4, 7, 6, 2, 3, 0, 1, 6, 7,
    4, 5, 3, 2, 1, 0, 7, 6, 5, 4, 4, 5, 6, 7, 0, 1, 2, 3, 5, 4, 7, 6,
    1, 0, 3, 2, 6, 7, 4, 5, 2, 3, 0, 1, 7, 6, 5, 4, 3, 2, 1, 0,
};

int stack_base[3] = {0, STACK, STACK + STACK};

int len_m, len_b, len, input_len, pc, ch, prev, i, op, n, k, v, j, a, b, c, t,
    next_pc, out;
int ops[3];
int stack_len[3]; /* stack depth of each machine */
int input_pos[3]; /* input position of each machine */
int p_pc[3];      /* proposed next PC */
int p_out[3];     /* proposed output, or -1 */
int iseq_m[PROG];
int iseq_b[PROG];
int stack[STACK + STACK + STACK];
int input[INPUT];

/* push and pop act on the stack of machine i */
int pop(void) {
    if (stack_len[i] == 0) return 0;
    stack_len[i]--;
    return stack[stack_base[i] + stack_len[i]];
}

void push(int x) {
    stack[stack_base[i] + stack_len[i]] = x;
    stack_len[i]++;
}

int main(void) {
    /* the program: symbols of ALPHABET_M and ALPHABET_B, '#' comments, blank
     * line ends */
    prev = '\n';
    for (;;) {
        ch = getchar();
        if (ch == -1) break;
        if (ch == '\n' && prev == '\n') break;
        if (ch == '#') {
            while (ch != -1 && ch != '\n') ch = getchar();
            if (ch == -1) break;
        } else {
            for (op = 0; op < 8; op++) {
                if (ALPHABET_M[op] == ch) iseq_m[len_m++] = op;
                if (ALPHABET_B[op] == ch) iseq_b[len_b++] = op;
            }
        }
        prev = ch;
    }
    /* pad with OUT */
    len = len_m > len_b ? len_m : len_b;
    while (len_m < len) iseq_m[len_m++] = 0;
    while (len_b < len) iseq_b[len_b++] = 0;

    /* the rest is the input of the program */
    for (;;) {
        ch = getchar();
        if (ch == -1) break;
        input[input_len++] = ch;
    }

    pc = 0;
    while (pc >= 0 && pc < len) {
        ops[0] = iseq_m[pc];
        ops[1] = iseq_b[pc];
        ops[2] = xor_table[ops[0] + ops[0] + ops[0] + ops[0] + ops[0] + ops[0] +
                           ops[0] + ops[0] + ops[1]];
        for (i = 0; i < 3; i++) {
            op = ops[i];
            p_pc[i] = pc + 1;
            p_out[i] = -1;
            if (op == 0) { /* OUT */
                v = stack_len[i] == 0 ? 0
                                      : stack[stack_base[i] + stack_len[i] - 1];
                while (v < 0) v += 256;
                while (v >= 256) v -= 256;
                p_out[i] = v;
            } else if (op == 1) { /* ONE */
                push(1);
            } else if (op == 2) { /* DUP */
                a = pop();
                push(a);
                push(a);
            } else if (op == 3) { /* ROT */
                n = pop();
                if (stack_len[i] > 0) {
                    if (n >= 0) {
                        k = n < 1 ? 1 : n;
                        if (k > stack_len[i]) k = stack_len[i];
                        /* move depth-k element to top */
                        j = stack_base[i] + stack_len[i] - k;
                        v = stack[j];
                        while (j < stack_base[i] + stack_len[i] - 1) {
                            stack[j] = stack[j + 1];
                            j++;
                        }
                        stack[j] = v;
                    } else {
                        k = 0 - n;
                        if (k > stack_len[i]) k = stack_len[i];
                        /* move top element to depth k */
                        j = stack_base[i] + stack_len[i] - 1;
                        v = stack[j];
                        while (j > stack_base[i] + stack_len[i] - k) {
                            stack[j] = stack[j - 1];
                            j--;
                        }
                        stack[j] = v;
                    }
                }
            } else if (op == 4) { /* POP */
                pop();
            } else if (op == 5) { /* IN */
                ch = -1;
                if (input_pos[i] < input_len) {
                    ch = input[input_pos[i]];
                    input_pos[i]++;
                }
                push(ch);
            } else if (op == 6) { /* JZ */
                t = pop();
                c = pop();
                if (c == 0) p_pc[i] = pc + t;
            } else { /* SUB */
                b = pop();
                a = pop();
                push(a - b);
            }
        }
        /* the next PC by majority, the output by unanimity */
        next_pc = p_pc[0] == p_pc[1] || p_pc[0] == p_pc[2] ? p_pc[0]
                  : p_pc[1] == p_pc[2]                     ? p_pc[1]
                                                           : -1;
        out = p_out[0] == p_out[1] && p_out[1] == p_out[2] ? p_out[0] : -1;
        if (next_pc < 0) break; /* no majority */
        if (out >= 0) putchar(out);
        pc = next_pc;
    }
    return 0;
}
