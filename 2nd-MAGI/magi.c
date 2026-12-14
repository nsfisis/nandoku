#include <ctype.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef enum {
    OUT,
    ONE,
    DUP,
    ROT,
    POP,
    IN,
    JZ,
    SUB,
} OPCODE;

// indexed by opcode
static const char* OPNAMES[] = {
    "OUT", "ONE", "DUP", "ROT", "POP", "IN", "JZ", "SUB",
};
static const char* ALPHABET_M = ".+=@_,?-";
static const char* ALPHABET_B = ";*&%^$!~";

// ring buffer
typedef struct {
    int64_t* buf;
    size_t capacity, head, len;
} Stack;

static int64_t* stack_at(Stack* s, size_t i) {
    return &s->buf[(s->head + i) % s->capacity];
}

static void stack_grow(Stack* s) {
    size_t cap = s->capacity ? s->capacity * 2 : 16;
    int64_t* buf = malloc(cap * sizeof(*buf));
    if (!buf) {
        fprintf(stderr, "fatal: out of memory\n");
        exit(2);
    }
    for (size_t i = 0; i < s->len; i++) {
        buf[i] = *stack_at(s, i);
    }
    free(s->buf);
    s->buf = buf;
    s->capacity = cap;
    s->head = 0;
}

static void stack_push(Stack* s, int64_t v) {
    if (s->len == s->capacity) {
        stack_grow(s);
    }
    *stack_at(s, s->len++) = v;
}

static int64_t stack_pop(Stack* s) {
    return s->len ? *stack_at(s, --s->len) : 0;
}

static int64_t stack_top(Stack* s) {
    return s->len ? *stack_at(s, s->len - 1) : 0;
}

static int64_t stack_remove(Stack* s, size_t i) {
    int64_t v = *stack_at(s, i);
    if (i < s->len - 1 - i) {
        for (size_t k = i; k > 0; k--) {
            *stack_at(s, k) = *stack_at(s, k - 1);
        }
        s->head = (s->head + 1) % s->capacity;
    } else {
        for (size_t k = i; k + 1 < s->len; k++) {
            *stack_at(s, k) = *stack_at(s, k + 1);
        }
    }
    s->len--;
    return v;
}

static void stack_insert(Stack* s, size_t i, int64_t v) {
    if (s->len == s->capacity) {
        stack_grow(s);
    }

    if (i < s->len - i) {
        s->head = (s->head + s->capacity - 1) % s->capacity;
        for (size_t k = 0; k < i; k++) {
            *stack_at(s, k) = *stack_at(s, k + 1);
        }
    } else {
        for (size_t k = s->len; k > i; k--) {
            *stack_at(s, k) = *stack_at(s, k - 1);
        }
    }
    *stack_at(s, i) = v;
    s->len++;
}

// depth 1 points to the top
static void stack_rot(Stack* s, int64_t n) {
    if (s->len == 0) return;

    if (n >= 0) {
        size_t k = n < 1 ? 1 : (uint64_t)n > s->len ? s->len : (size_t)n;
        // move depth-k element to top
        stack_push(s, stack_remove(s, s->len - k));
    } else {
        uint64_t m = -(uint64_t)n;
        size_t k = m > s->len ? s->len : (size_t)m;
        size_t i = s->len - k;
        // move top element to depth k
        stack_insert(s, i, stack_pop(s));
    }
}

static void stack_print(FILE* fp, Stack* s, size_t limit) {
    fputc('[', fp);
    size_t from = limit < s->len ? s->len - limit : 0;
    if (from > 0) {
        fprintf(fp, ".. ");
    }
    for (size_t i = from; i < s->len; i++) {
        if (i > from) {
            fputc(' ', fp);
        }
        fprintf(fp, "%lld", (long long)*stack_at(s, i));
    }
    fputc(']', fp);
}

typedef struct {
    unsigned char* buf;
    size_t len;
    size_t capacity;
    bool eof;
} Input;

static int input_get(Input* input, size_t pos) {
    while (!input->eof && input->len <= pos) {
        if (input->len + 1024 > input->capacity) {
            input->capacity = input->capacity ? input->capacity * 2 : 2048;
            input->buf = realloc(input->buf, input->capacity);
            if (!input->buf) {
                fprintf(stderr, "fatal: out of memory\n");
                exit(2);
            }
        }
        size_t read = fread(input->buf + input->len, 1, 1024, stdin);
        if (read == 0) {
            input->eof = true;
        }
        input->len += read;
    }

    return pos < input->len ? input->buf[pos] : -1;
}

typedef struct {
    Stack stack;
    size_t input_pos;
} Machine;

typedef struct {
    int64_t pc;
    int out;  // -1 for no output
} Proposal;

static int64_t wrap_sub(int64_t a, int64_t b) {
    return (int64_t)((uint64_t)a - (uint64_t)b);
}

static int64_t wrap_add(int64_t a, int64_t b) {
    return (int64_t)((uint64_t)a + (uint64_t)b);
}

static Proposal execute(Machine* machine, Input* in, OPCODE op, int64_t pc) {
    Stack* s = &machine->stack;
    Proposal p = {pc + 1, -1};
    switch (op) {
        case OUT:
            p.out = (int)(((stack_top(s) % 256) + 256) % 256);
            break;
        case ONE:
            stack_push(s, 1);
            break;
        case DUP: {
            int64_t a = stack_pop(s);
            stack_push(s, a);
            stack_push(s, a);
            break;
        }
        case ROT:
            stack_rot(s, stack_pop(s));
            break;
        case POP:
            stack_pop(s);
            break;
        case IN: {
            int ch = input_get(in, machine->input_pos);
            if (ch >= 0) {
                machine->input_pos++;
            }
            stack_push(s, (int64_t)ch);
            break;
        }
        case JZ: {
            int64_t t = stack_pop(s);
            int64_t c = stack_pop(s);
            if (c == 0) {
                p.pc = wrap_add(pc, t);
            }
            break;
        }
        case SUB: {
            int64_t b = stack_pop(s);
            int64_t a = stack_pop(s);
            stack_push(s, wrap_sub(a, b));
            break;
        }
    }
    return p;
}

typedef struct {
    unsigned char* iseq_m;
    unsigned char* iseq_b;
    size_t len;
} Program;

static bool parse(FILE* fp, Program* prog) {
    size_t len_m = 0;
    size_t len_b = 0;
    size_t capacity = 1024;
    prog->iseq_m = malloc(capacity);
    prog->iseq_b = malloc(capacity);
    if (!prog->iseq_m || !prog->iseq_b) {
        fprintf(stderr, "fatal: out of memory\n");
        return false;
    }

    int ch;
    bool skip_comment = false;
    while ((ch = fgetc(fp)) != EOF) {
        if (ch == '\n') {
            skip_comment = false;
            continue;
        }
        if (skip_comment) continue;
        if (ch == '#') {
            skip_comment = true;
            continue;
        }
        if (isspace(ch)) continue;

        if (len_m == capacity || len_b == capacity) {
            capacity *= 2;
            prog->iseq_m = realloc(prog->iseq_m, capacity);
            prog->iseq_b = realloc(prog->iseq_b, capacity);
            if (!prog->iseq_m || !prog->iseq_b) {
                fprintf(stderr, "fatal: out of memory\n");
                return false;
            }
        }
        const char* im = strchr(ALPHABET_M, ch);
        const char* ib = strchr(ALPHABET_B, ch);
        if (im && *im) {
            prog->iseq_m[len_m++] = (unsigned char)(im - ALPHABET_M);
        } else if (ib && *ib) {
            prog->iseq_b[len_b++] = (unsigned char)(ib - ALPHABET_B);
        } else {
            fprintf(stderr, "fatal: an invalid symbol found: '%c'\n", ch);
            return false;
        }
    }
    // pad with OUT
    prog->len = len_m > len_b ? len_m : len_b;
    while (len_m < prog->len) {
        prog->iseq_m[len_m++] = OUT;
    }
    while (len_b < prog->len) {
        prog->iseq_b[len_b++] = OUT;
    }
    return true;
}

static void print_byte(FILE* fp, int b) {
    if (isprint(b))
        fprintf(fp, "'%c'", b);
    else
        fprintf(fp, "%d", b);
}

static void trace_step(int64_t pc, Program* prog, OPCODE ops[3],
                       Machine machines[3], Proposal p[3], int64_t next_pc,
                       int out) {
    fprintf(stderr, "%6lld %c%c |", (long long)pc, ALPHABET_M[prog->iseq_m[pc]],
            ALPHABET_B[prog->iseq_b[pc]]);

    for (int i = 0; i < 3; i++) {
        fprintf(stderr, " %-3s ", OPNAMES[ops[i]]);
        stack_print(stderr, &machines[i].stack, 8);
        fprintf(stderr, " |");
    }

    bool not_unanimous = p[0].pc != p[1].pc || p[1].pc != p[2].pc;
    if (next_pc < 0) {
        fprintf(stderr, " no majority");
    } else if (next_pc != pc + 1 || not_unanimous) {
        fprintf(stderr, " -> %lld", (long long)next_pc);
    }
    if (not_unanimous) {
        fprintf(stderr, " (%lld %lld %lld)", (long long)p[0].pc,
                (long long)p[1].pc, (long long)p[2].pc);
    }

    if (out >= 0) {
        fprintf(stderr, "  out ");
        print_byte(stderr, out);
    }
    fprintf(stderr, "\n");
}

static int run(Program* prog, bool enable_tracing) {
    Machine machines[3];
    Input in = {0};
    int64_t pc = 0;
    memset(machines, 0, sizeof(machines));

    while (0 <= pc && pc < prog->len) {
        OPCODE ops[3] = {
            prog->iseq_m[pc],
            prog->iseq_b[pc],
            prog->iseq_m[pc] ^ prog->iseq_b[pc],
        };
        Proposal p[3];
        for (int i = 0; i < 3; i++) {
            p[i] = execute(&machines[i], &in, ops[i], pc);
        }

        int64_t next_pc = p[0].pc == p[1].pc || p[0].pc == p[2].pc ? p[0].pc
                          : p[1].pc == p[2].pc                     ? p[1].pc
                                                                   : -1;
        int out = p[0].out == p[1].out && p[1].out == p[2].out ? p[0].out : -1;

        if (enable_tracing) {
            trace_step(pc, prog, ops, machines, p, next_pc, out);
        }
        if (next_pc < 0) {
            fprintf(stderr, "fatal: no majority at %lld\n", (long long)pc);
            return 1;
        }
        if (out >= 0) {
            fputc(out, stdout);
        }
        pc = next_pc;
    }
    return 0;
}

int main(int argc, char** argv) {
    bool enable_tracing = false;
    if (argc > 1 && strcmp(argv[1], "-t") == 0) {
        enable_tracing = true;
        argc--;
        argv++;
    }
    if (argc != 2) {
        fprintf(stderr, "usage: magi [-t] PROGRAM\n");
        return 2;
    }

    FILE* fp = fopen(argv[1], "rb");
    if (!fp) {
        perror(argv[1]);
        return 2;
    }

    Program prog;
    if (!parse(fp, &prog)) {
        return 2;
    }
    fclose(fp);

    return run(&prog, enable_tracing);
}
