#!/usr/bin/env python3
"""End-to-end tests for the C-to-Shiton AST frontend under moving/compacting GC.

Compiles multi-TU C + Shiton programs and standalone C programs via `shiton cc`
and runs every binary under skrun normal, -chaos, and -chaos-inplace modes.
"""
import argparse
import os
import subprocess
import sys
import tempfile


C_TU_A = r"""
typedef unsigned int u32;
typedef unsigned long size_t;
typedef signed char i8;
typedef unsigned char u8;

extern void *malloc(size_t n);
extern void *calloc(size_t cnt, size_t sz);
extern void *realloc(void *p, size_t n);
extern void free(void *p);
extern void *memcpy(void *dst, const void *src, size_t n);
extern void *memmove(void *dst, const void *src, size_t n);
extern void *memset(void *dst, int v, size_t n);
extern int memcmp(const void *a, const void *b, size_t n);
extern size_t strlen(const char *s);
extern int strcmp(const char *a, const char *b);
extern int strncmp(const char *a, const char *b, size_t n);
extern char *strcpy(char *dst, const char *src);
extern char *strchr(const char *s, int c);
extern char *strrchr(const char *s, int c);

/* Shiton callback defined in harness.sk */
extern int sk_callback(int x, int y);
extern void sk_force_gc(int full);

/* Cross-TU function defined in b.c */
extern int tu_b_compute(int x);
/** Doc comment on extern decl (tests Clang FullComment in VarDecl.inner) */
extern int shared_counter;

/* C99 static inline redeclaration without static */
static inline int redecl_static_fn(int x) { return x + 9; }
int redecl_static_fn(int x);

/* Linker set across TU A and TU B */
struct SetEntry {
    int id;
    int val;
};
static struct SetEntry set_entry_a = { 1, 100 };
static struct SetEntry const *const __set_my_items_a
    __attribute__((__section__("set_my_items"), __used__)) = &set_entry_a;
extern struct SetEntry const *const __start_set_my_items[];
extern struct SetEntry const *const __stop_set_my_items[];

/* Static struct with GCC/Clang flexible array member initializer + adjacent
 * global to verify allocation includes the flexible tail without overlap. */
static int fam_v1 = 11, fam_v2 = 22, fam_v3 = 33;
struct FamBox {
    int count;
    int *items[];
};
static struct FamBox global_fam = {
    .count = 3,
    .items = { &fam_v1, &fam_v2, &fam_v3 },
};
static unsigned int global_fam_guard = 0xdeadbeefu;

/* Packed struct with unaligned pointer-overlapping stores */
struct __attribute__((__packed__)) PackedHdr {
    u8 tag;
    u32 a;
    unsigned short b;
    unsigned long long c;
};

/* Unpacked struct punned via a local void* variable (tests cNoteVoidVarCast) */
struct UnpackedPun {
    u32 a;
    u32 b;
    u32 c;
    u32 d;
};

/* File-scope compound literals (pointer-containing and pure-scalar) */
struct PtrLitPair {
    int *p;
    int tag;
};
struct ScalarLitPair {
    u32 x;
    u32 y;
};
static struct PtrLitPair *g_file_ptr_lit = &(struct PtrLitPair){ &fam_v1, 77 };
static struct ScalarLitPair *g_file_sc_lit = &(struct ScalarLitPair){ 123u, 456u };

/* Struct with embedded union: safe scalar field next to pointer-bearing arm */
struct MixedUnionObj {
    int *head;
    union {
        struct {
            int *uptr;
            u32 safe_word;
            u32 safe_word2;
        } arm_a;
        struct {
            u32 pun_word0;
            u32 safe_alias1;
        } arm_b;
        u8 raw[16];
    } body;
};

/* Struct with embedded pointer + offsetof-sized bcopy/memmove */
struct ExtCopyBox {
    u32 size;
    u32 flags;
    int *buf;
    int *tail;
};

static int touch_stack_ptrs(int *a, int *b) {
    int *arr[4] = { a, b, a, b };
    sk_force_gc(0);
    return *arr[0] + *arr[1] + *arr[2] + *arr[3];
}

static int reuse_stack_scalars(int seed) {
    u32 vals[4];
    vals[0] = (u32)seed + 1u;
    vals[1] = (u32)seed + 2u;
    vals[2] = (u32)seed + 3u;
    vals[3] = (u32)seed + 4u;
    sk_force_gc(1);
    return (int)(vals[0] + vals[1] + vals[2] + vals[3]);
}

/* Variadic sum accepting GC heap pointers across forced GC */
static int sum_variadic_ptrs(int count, ...) {
    __builtin_va_list ap, cp;
    __builtin_va_start(ap, count);
    __builtin_va_copy(cp, ap);
    int total = 0;
    for (int i = 0; i < count; i++) {
        int *p = __builtin_va_arg(ap, int *);
        int mul = __builtin_va_arg(ap, int);
        sk_force_gc(0);
        total += (*p) * mul;
    }
    __builtin_va_end(ap);
    /* Verify va_copy also survived GC with relocated pointers */
    int first_val = *(__builtin_va_arg(cp, int *));
    __builtin_va_end(cp);
    return total + first_val;
}

#define TEST_IOCTL_A ((unsigned long)0x80000000ul | ((sizeof(int) & 0x1ffful) << 16) | ((unsigned long)'f' << 8) | 126ul)
#define TEST_IOCTL_B ((unsigned long)0x40000000ul | ((sizeof(long long) & 0x1ffful) << 16) | ((unsigned long)'s' << 8) | 7ul)

static int test_expr_switch(unsigned long cmd) {
    /* Also verify 0-case default-only switch */
    int bonus = 0;
    switch (cmd) {
    default:
        bonus = 1;
        break;
    }
    switch (cmd) {
    case TEST_IOCTL_A:
        return 100 + bonus;
    case TEST_IOCTL_B:
        return 200 + bonus;
    default:
        return -1;
    }
}

static unsigned long long test_mask_all_ones(unsigned long long x) {
    return x & ~0ULL;
}

/* Static symbol with same name as in b.c (tests per-TU mangling) */
static int helper(int x) { return x * 3 + 1; }
static int local_state = 10;

struct Bits {
    int s3 : 3;
    unsigned u5 : 5;
    unsigned big : 12;
    union {
        int ival;
        void *pval;
    };
    int is_ptr;
};

struct Pair {
    int a;
    int *p;
};

struct Node {
    struct Node *next;
    struct Bits bits;
    int id;
    int *self_ref;
    int payload[4];
};

static struct Node *global_head = (struct Node *)0;
static struct Bits global_bits = { .s3 = -3, .u5 = 19, .big = 0xabc, .ival = 777, .is_ptr = 0 };
static const char magic_bytes[8] = "\0asm\1\0\0\0";

typedef int (*binop_fn)(int, int);

static int fn_add(int a, int b) { return a + b; }
static int fn_mul(int a, int b) { return a * b; }

struct Ops {
    void *raw_fn;
    binop_fn op;
};

/* Pass and return struct containing a GC pointer by value! */
struct Pair bump_pair(struct Pair in, int delta) {
    int *fresh = (int *)malloc(sizeof(int));
    *fresh = *(in.p) + delta;
    sk_force_gc(0);
    in.a += delta;
    in.p = fresh;
    return in;
}

static int bump_param_addr(int x) {
    int *p = &x;
    *p += 5;
    return x;
}

static int static_local_counter(void) {
    static int hits = 100;
    hits += 7;
    return hits;
}

static int test_switch_and_goto(int n) {
    int acc = 0;
    int i = 0;
again:
    switch (i) {
    case 0:
        acc += 1;
        /* intentional fallthrough */
    case 1:
        acc += 2;
        break;
    case 2 ... 4:
        acc += i * 10;
        break;
    default:
        acc += 100;
        break;
    }
    i++;
    if (i < n)
        goto again;
    return acc;
}

/* 19. Binary-search switch (>= 6 cases, signed negative & unsigned high-bit) */
static int test_bsearch_signed(int k) {
    int acc = 0;
    switch (k) {
    case -100: acc = 1; break;
    case -1:   acc = 2; break;
    case 0:    acc = 3; break;
    case 5:    acc = 4; /* fallthrough */
    case 6:    acc += 10; break;
    case 42:   acc = 50; break;
    case 999:  acc = 60; break;
    default:   acc = -7; break;
    }
    return acc;
}

static int test_bsearch_unsigned(unsigned k) {
    switch (k) {
    case 0u:          return 11;
    case 7u:          return 22;
    case 15u:         return 33;
    case 100u:        return 44;
    case 0x7fffffffu: return 55;
    case 0x80000000u: return 66;
    case 0xffffffffu: return 77;
    default:          return 99;
    }
}

/* 20. Static OP_DATA constant globals (bitfields, union, fnptr table, null ptr) */
static int fn_add1(int x) { return x + 1; }
static int fn_mul3(int x) { return x * 3; }

struct ConstGlobalRec {
    unsigned bf_a : 5;
    unsigned bf_b : 11;
    int      tag;
    union {
        unsigned u;
        short    s;
    } uval;
    int     *nilp;
    int    (*op)(int);
};

static const struct ConstGlobalRec g_const_recs[2] = {
    { 19u, 0x3a5u, -42, { .u = 0x12345678u }, (int *)0, fn_add1 },
    { 7u,  0x555u,  88, { .u = 0x89abcdefu }, (int *)0, fn_mul3 },
};

/* 21. C99 prefix-struct inheritance (cIsPrefixRecord) */
struct PrefixBase {
    int     *bptr;
    unsigned btag;
};

struct PrefixDerived {
    struct PrefixBase base;
    int              *dptr;
    unsigned          extra;
};

static unsigned touch_prefix_base(struct PrefixBase *b, unsigned delta) {
    b->btag += delta;
    return b->btag;
}

/* 22. Cross-TU forward-decl struct with pointer in TU_B */
struct CrossFwd;
extern struct CrossFwd *tu_b_make_cross(int val);
extern int tu_b_read_cross(struct CrossFwd *c);

struct CrossPunTarget {
    unsigned w0;
    unsigned w1;
};

static void poke_cross_as_target(struct CrossFwd *c) {
    struct CrossPunTarget *t = (struct CrossPunTarget *)c;
    t->w1 = 0x55aa1234u;
}

/* 23. Tracked scalar-field memcpy/bcopy/memset + dynamic scalar-src copy */
struct OptRec {
    int     *keep_a;
    unsigned tsval;
    unsigned tsecr;
    unsigned short mss;
    unsigned short pad;
    int     *keep_b;
};

static void copy_dyn_opt(unsigned char *dst, int n) {
    unsigned char opt[40];
    for (int i = 0; i < n; i++) opt[i] = (unsigned char)(i * 3 + 5);
    memcpy(dst, opt, (size_t)n);
}

/* 24. Sized scalar local SROA (1B, 2B, 4B) + chained pointer assignment */
static void bump_u8(unsigned char *p) { *p = (unsigned char)(*p + 3); }
static void bump_u16(unsigned short *p) { *p = (unsigned short)(*p + 7); }
static void bump_u32(unsigned *p) { *p += 11u; }

struct ChainNode {
    int *p;
    int  val;
};

/* 25. Aligned & unaligned cCopySmall with GC pointers */
struct AlignedCopy16 {
    int     *p0;
    unsigned s0;
    int     *p1;
    unsigned s1;
};

int c_run_all_tests(void) {
    /* 1. Multi-TU static isolation & shared globals */
    if (helper(4) != 13) return 1;
    if (tu_b_compute(4) != 24) return 2;
    if (local_state != 10) return 3;
    shared_counter += 5;
    if (shared_counter != 47) return 4;

    /* 2. Global struct init & bitfields */
    if (global_bits.s3 != -3) return 5;
    if (global_bits.u5 != 19) return 6;
    if (global_bits.big != 0xabc) return 7;
    if (global_bits.ival != 777) return 8;
    global_bits.s3 += 1;
    global_bits.u5 -= 4;
    if (global_bits.s3 != -2 || global_bits.u5 != 15) return 9;

    /* 3. Embedded NUL string literal & string ops */
    if (memcmp(magic_bytes, "\0asm\1\0\0\0", 8) != 0) return 10;
    char sbuf[32] = "hello";
    if (strlen(sbuf) != 5) return 11;
    strcpy(sbuf + 5, "_world");
    if (strcmp(sbuf, "hello_world") != 0) return 12;
    if (strncmp(sbuf, "hello_xyz", 6) != 0) return 13;
    char *ch1 = strchr(sbuf, 'o');
    char *ch2 = strrchr(sbuf, 'o');
    if (!ch1 || !ch2 || (int)(ch2 - ch1) != 3) return 14;

    /* 4. Dynamic GC heap list + untagged unions + interior pointers */
    struct Node *head = (struct Node *)0;
    for (int i = 0; i < 64; i++) {
        struct Node *nd = (struct Node *)malloc(sizeof(struct Node));
        nd->next = head;
        nd->id = i;
        nd->bits.s3 = (i & 3) - 2;
        nd->bits.u5 = (unsigned)(i & 31);
        nd->bits.big = (unsigned)(i * 17);
        nd->self_ref = &nd->payload[2];
        nd->payload[2] = i * 11 + 3;
        if ((i & 1) == 0) {
            int *box = (int *)malloc(sizeof(int));
            *box = i * 100 + 9;
            nd->bits.pval = (void *)box;
            nd->bits.is_ptr = 1;
        } else {
            nd->bits.ival = i * 7 + 5;
            nd->bits.is_ptr = 0;
        }
        head = nd;
        if ((i & 7) == 0) {
            (void)malloc(2048);
        }
    }
    global_head = head;
    sk_force_gc(0);
    sk_force_gc(1);

    /* Flip union variants (ptr <-> int) across old objects + young allocations */
    struct Node *cur = global_head;
    while (cur != (struct Node *)0) {
        if (cur->self_ref != &cur->payload[2]) return 20;
        if (*(cur->self_ref) != cur->id * 11 + 3) return 21;
        if (cur->bits.is_ptr) {
            int *box = (int *)cur->bits.pval;
            if (*box != cur->id * 100 + 9) return 22;
            cur->bits.ival = cur->id * 7 + 5;
            cur->bits.is_ptr = 0;
        } else {
            if (cur->bits.ival != cur->id * 7 + 5) return 23;
            int *fresh = (int *)malloc(sizeof(int));
            *fresh = cur->id * 100 + 9;
            cur->bits.pval = (void *)fresh;
            cur->bits.is_ptr = 1;
        }
        cur = cur->next;
    }
    sk_force_gc(0);
    sk_force_gc(1);

    int seen = 0;
    for (cur = global_head; cur != (struct Node *)0; cur = cur->next) {
        if (cur->self_ref != &cur->payload[2]) return 24;
        if (cur->bits.is_ptr) {
            int *box = (int *)cur->bits.pval;
            if (*box != cur->id * 100 + 9) return 25;
        } else {
            if (cur->bits.ival != cur->id * 7 + 5) return 26;
        }
        seen++;
    }
    if (seen != 64) return 27;
    global_head = (struct Node *)0;

    /* 5. Pass & return struct containing pointer by value */
    int *v0 = (int *)malloc(sizeof(int));
    *v0 = 50;
    struct Pair p0 = { .a = 10, .p = v0 };
    struct Pair p1 = bump_pair(p0, 7);
    sk_force_gc(1);
    if (p0.a != 10 || *(p0.p) != 50) return 30;
    if (p1.a != 17 || *(p1.p) != 57) return 31;

    /* 6. Function pointers (C functions, void* cast, Shiton callback!) */
    struct Ops ops;
    ops.raw_fn = (void *)fn_add;
    ops.op = fn_mul;
    binop_fn f1 = (binop_fn)ops.raw_fn;
    if (f1(6, 7) != 13) return 40;
    if (ops.op(6, 7) != 42) return 41;
    binop_fn cb = sk_callback;
    if (cb(10, 20) != 130) return 42;

    /* 7. Switch fallthrough, GNU range, goto, stmt-expr, compound literal */
    if (test_switch_and_goto(6) != 195) return 50;
    int st_res = ({ int q = 4; q *= 5; q + 2; });
    if (st_res != 22) return 51;
    int cl_res = ((struct Pair){ .a = 99, .p = v0 }).a;
    if (cl_res != 99) return 52;

    /* 8. Address-taken param, static local, realloc/memmove, builtins */
    if (bump_param_addr(12) != 17) return 60;
    if (static_local_counter() != 107) return 61;
    if (static_local_counter() != 114) return 62;

    int *arr = (int *)calloc(4, sizeof(int));
    for (int i = 0; i < 4; i++) arr[i] = i + 10;
    arr = (int *)realloc(arr, 8 * sizeof(int));
    memmove(arr + 2, arr, 4 * sizeof(int));
    memset(arr, 0, 2 * sizeof(int));
    sk_force_gc(1);
    if (arr[0] != 0 || arr[1] != 0 || arr[2] != 10 || arr[5] != 13) return 63;

    if (__builtin_bswap32(0x12345678u) != 0x78563412u) return 64;
    if (__builtin_clz(1u << 20) != 11) return 65;
    if (__builtin_ctz(1u << 20) != 20) return 66;
    if (__builtin_popcount(0x55555555u) != 16) return 67;

    /* 9. Short-circuit evaluation */
    int sc = 0;
    if (0 && (++sc)) return 68;
    if (1 || (++sc)) { /* ok */ }
    if (sc != 0) return 69;

    /* 10. Linker set (__section("set_*") + __start/__stop) across TUs */
    int set_sum = 0;
    int set_cnt = 0;
    for (struct SetEntry const *const *it = __start_set_my_items;
         it < __stop_set_my_items; it++) {
        set_sum += (*it)->id * 1000 + (*it)->val;
        set_cnt++;
    }
    if (set_cnt != 2 || set_sum != 3300) return 70;

    /* 11. Static flexible array member initializer & guard integrity */
    if (global_fam.count != 3) return 71;
    if (*global_fam.items[0] != 11 || *global_fam.items[1] != 22 ||
        *global_fam.items[2] != 33) return 72;
    if (global_fam_guard != 0xdeadbeefu) return 73;

    /* 12. Expression-valued switch cases (unsigned 32-bit ioctl constants) */
    if (test_expr_switch(TEST_IOCTL_A) != 101) return 74;
    if (test_expr_switch(TEST_IOCTL_B) != 201) return 75;
    if (test_expr_switch(0x1234ul) != -1) return 76;

    /* 13. Variadic va_start / va_arg / va_copy with GC heap pointers */
    int *vp1 = (int *)malloc(sizeof(int));
    int *vp2 = (int *)malloc(sizeof(int));
    *vp1 = 13;
    *vp2 = 29;
    int vsum = sum_variadic_ptrs(2, vp1, 3, vp2, 5);
    sk_force_gc(1);
    if (vsum != 13 * 3 + 29 * 5 + 13) return 77;
    if (*vp1 != 13 || *vp2 != 29) return 78;

    /* 14. _Generic selection, atomics, ffs, wrapping shifts, & ~0ULL */
    int g_int = _Generic((int)0, int: 11, long long: 22, default: 33);
    int g_ll = _Generic((long long)0, int: 11, long long: 22, default: 33);
    if (g_int != 11 || g_ll != 22) return 79;

    int atom = 10;
    if (__atomic_load_n(&atom, __ATOMIC_SEQ_CST) != 10) return 80;
    __atomic_store_n(&atom, 20, __ATOMIC_SEQ_CST);
    if (__atomic_fetch_add(&atom, 5, __ATOMIC_SEQ_CST) != 20 || atom != 25) return 81;
    int exp = 25;
    if (!__atomic_compare_exchange_n(&atom, &exp, 40, 0, __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST) || atom != 40) return 82;
    if (__sync_fetch_and_add(&atom, 2) != 40 || atom != 42) return 83;

    if (__builtin_ffs(0) != 0 || __builtin_ffs(0x10) != 5) return 84;
    if (__builtin_ffsll(0ULL) != 0 || __builtin_ffsll(1ULL << 40) != 41) return 85;
    if ((1 << 31) != (int)0x80000000u) return 86;
    if (test_mask_all_ones(0x123456789abcdef0ULL) != 0x123456789abcdef0ULL) return 87;
    if (redecl_static_fn(5) != 14) return 88;

    /* 15. Unaligned packed struct stores over previously-tagged memory */
    void *raw = malloc(32);
    void **as_ptrs = (void **)raw;
    as_ptrs[0] = (void *)vp1;
    as_ptrs[1] = (void *)vp2;
    as_ptrs[2] = (void *)vp1;
    struct PackedHdr *ph = (struct PackedHdr *)raw;
    ph->tag = 0x5a;
    ph->a = 0xdeadbeefu;
    ph->b = 0xcafeu;
    ph->c = 0x0102030405060708ULL;
    sk_force_gc(1);
    if (ph->tag != 0x5a || ph->a != 0xdeadbeefu || ph->b != 0xcafeu ||
        ph->c != 0x0102030405060708ULL) return 89;

    /* 16. Unpacked void* multi-cast punning + straight-line cTagClear coalescing */
    void *raw2 = malloc(32);
    void **as_ptrs2 = (void **)raw2;
    as_ptrs2[0] = (void *)vp1;
    as_ptrs2[1] = (void *)vp2;
    as_ptrs2[2] = (void *)vp1;
    as_ptrs2[3] = (void *)vp2;
    struct UnpackedPun *up = (struct UnpackedPun *)raw2;
    up->a = 0x11223344u;
    up->b = 0x55667788u;
    up->c = 0x99aabbccu;
    up->d = 0xddeeff00u;
    sk_force_gc(1);
    if (up->a != 0x11223344u || up->b != 0x55667788u ||
        up->c != 0x99aabbccu || up->d != 0xddeeff00u) return 90;

    /* 17. File-scope CompoundLiteralExpr survival across init & full GC */
    sk_force_gc(1);
    if (!g_file_ptr_lit || *g_file_ptr_lit->p != 11 || g_file_ptr_lit->tag != 77) return 91;
    if (!g_file_sc_lit || g_file_sc_lit->x != 123u || g_file_sc_lit->y != 456u) return 92;

    /* 18. Per-word union pointer overlap + offsetof/sizeof memmove + stack tag reuse */
    struct MixedUnionObj *mu = (struct MixedUnionObj *)calloc(1, sizeof(*mu));
    mu->head = vp1;
    mu->body.arm_a.uptr = vp2;
    mu->body.arm_a.safe_word = 0x12345678u;
    mu->body.arm_a.safe_word2 = 0x87654321u;
    sk_force_gc(1);
    if (*mu->head != 13 || *mu->body.arm_a.uptr != 29 ||
        mu->body.arm_a.safe_word != 0x12345678u ||
        mu->body.arm_a.safe_word2 != 0x87654321u) return 93;
    /* Overwrite union word 0 (overlapping arm_a.uptr!) with a scalar */
    mu->body.arm_b.pun_word0 = 0xdeadc0deu;
    mu->body.arm_b.safe_alias1 = 0x0badf00du;
    sk_force_gc(1);
    if (*mu->head != 13 || mu->body.arm_b.pun_word0 != 0xdeadc0deu ||
        mu->body.arm_b.safe_alias1 != 0x0badf00du) return 94;

    /* Small constant memmove via sizeof / offsetof carrying live GC pointers */
    struct ExtCopyBox *eb1 = (struct ExtCopyBox *)calloc(1, sizeof(*eb1));
    struct ExtCopyBox *eb2 = (struct ExtCopyBox *)calloc(1, sizeof(*eb2));
    eb1->size = 4096u;
    eb1->flags = 7u;
    eb1->buf = vp1;
    eb1->tail = vp2;
    memmove(eb2, eb1, (size_t)&((struct ExtCopyBox *)0)->tail);
    eb1->buf = (int *)0;
    sk_force_gc(1);
    if (eb2->size != 4096u || eb2->flags != 7u || !eb2->buf || *eb2->buf != 13 || eb2->tail != (int *)0) return 95;
    memset(eb2, 0, sizeof(*eb2));
    sk_force_gc(1);
    if (eb2->size != 0u || eb2->buf != (int *)0) return 96;

    /* Stack slot reuse: pointer frame followed by scalar frame + full GC */
    if (touch_stack_ptrs(vp1, vp2) != 84) return 97;
    if (reuse_stack_scalars(100) != 410) return 98;

    /* 19. Binary-search SwitchStmt (signed negative & unsigned high-bit) */
    if (test_bsearch_signed(-100) != 1 || test_bsearch_signed(-1) != 2 ||
        test_bsearch_signed(0) != 3 || test_bsearch_signed(5) != 14 ||
        test_bsearch_signed(6) != 10 || test_bsearch_signed(42) != 50 ||
        test_bsearch_signed(999) != 60 || test_bsearch_signed(7) != -7)
        return 99;
    if (test_bsearch_unsigned(0u) != 11 || test_bsearch_unsigned(7u) != 22 ||
        test_bsearch_unsigned(15u) != 33 || test_bsearch_unsigned(100u) != 44 ||
        test_bsearch_unsigned(0x7fffffffu) != 55 ||
        test_bsearch_unsigned(0x80000000u) != 66 ||
        test_bsearch_unsigned(0xffffffffu) != 77 ||
        test_bsearch_unsigned(50u) != 99)
        return 100;

    /* 20. Static OP_DATA constant C globals */
    sk_force_gc(1);
    if (g_const_recs[0].bf_a != 19u || g_const_recs[0].bf_b != 0x3a5u ||
        g_const_recs[0].tag != -42 || g_const_recs[0].uval.u != 0x12345678u ||
        g_const_recs[0].nilp != (int *)0 || g_const_recs[0].op(10) != 11)
        return 101;
    if (g_const_recs[1].bf_a != 7u || g_const_recs[1].bf_b != 0x555u ||
        g_const_recs[1].tag != 88 || g_const_recs[1].uval.u != 0x89abcdefu ||
        g_const_recs[1].nilp != (int *)0 || g_const_recs[1].op(10) != 30)
        return 102;

    /* 21. C99 prefix-struct inheritance upcast/downcast across GC */
    struct PrefixDerived *pd = (struct PrefixDerived *)calloc(1, sizeof(*pd));
    pd->base.bptr = vp1;
    pd->base.btag = 10u;
    pd->dptr = vp2;
    pd->extra = 20u;
    struct PrefixBase *pb = (struct PrefixBase *)pd;
    if (touch_prefix_base(pb, 5u) != 15u) return 103;
    struct PrefixDerived *pd2 = (struct PrefixDerived *)pb;
    pd2->extra += 7u;
    sk_force_gc(1);
    if (*pd2->base.bptr != 13 || pd2->base.btag != 15u ||
        *pd2->dptr != 29 || pd2->extra != 27u)
        return 104;

    /* 22. Cross-TU forward-decl deferredCasts + completeRecs */
    struct CrossFwd *cf = tu_b_make_cross(77);
    poke_cross_as_target(cf);
    sk_force_gc(1);
    if (tu_b_read_cross(cf) != 77) return 105;

    /* 23. Tracked scalar-field memcpy/memset + dynamic scalar-src copy */
    struct OptRec *opt_rec = (struct OptRec *)calloc(1, sizeof(*opt_rec));
    opt_rec->keep_a = vp1;
    opt_rec->keep_b = vp2;
    unsigned char wire[12] = { 0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88, 0xaa, 0xbb, 0, 0 };
    memcpy(&opt_rec->tsval, wire, 4);
    memcpy(&opt_rec->tsecr, wire + 4, 4);
    memcpy(&opt_rec->mss, wire + 8, 2);
    unsigned char out_wire[16];
    memcpy(out_wire, &opt_rec->tsval, 4);
    copy_dyn_opt(out_wire + 4, 10);
    sk_force_gc(1);
    if (*opt_rec->keep_a != 13 || *opt_rec->keep_b != 29 ||
        opt_rec->tsval != 0x44332211u || opt_rec->tsecr != 0x88776655u ||
        opt_rec->mss != 0xbbaau || out_wire[0] != 0x11 || out_wire[4] != 5 || out_wire[13] != 32)
        return 106;
    memset(&opt_rec->tsecr, 0, 4);
    sk_force_gc(1);
    if (opt_rec->tsecr != 0u || *opt_rec->keep_a != 13 || *opt_rec->keep_b != 29)
        return 107;

    /* 24. Sized scalar local SROA + chained cStorePtrNonNull assignment */
    unsigned char l8 = 10;
    unsigned short l16 = 200;
    unsigned l32 = 3000u;
    bump_u8(&l8);
    bump_u16(&l16);
    bump_u32(&l32);
    if (l8 != 13 || l16 != 207 || l32 != 3011u) return 108;
    struct ChainNode *cn1 = (struct ChainNode *)calloc(1, sizeof(*cn1));
    struct ChainNode *cn2 = (struct ChainNode *)calloc(1, sizeof(*cn2));
    cn1->val = 555;
    cn1->p = cn2->p = &cn1->val;
    sk_force_gc(1);
    if (*cn1->p != 555 || *cn2->p != 555) return 109;

    /* 25. Aligned 16B cCopySmall carrying live GC pointers across GC */
    struct AlignedCopy16 *ac1 = (struct AlignedCopy16 *)calloc(1, sizeof(*ac1));
    struct AlignedCopy16 *ac2 = (struct AlignedCopy16 *)calloc(1, sizeof(*ac2));
    ac1->p0 = vp1; ac1->s0 = 0x10203040u;
    ac1->p1 = vp2; ac1->s1 = 0x50607080u;
    *ac2 = *ac1;
    ac1->p0 = (int *)0; ac1->p1 = (int *)0;
    sk_force_gc(1);
    if (*ac2->p0 != 13 || ac2->s0 != 0x10203040u ||
        *ac2->p1 != 29 || ac2->s1 != 0x50607080u)
        return 110;

    free(arr);
    return 0;
}
"""

C_TU_B = r"""
/* Second translation unit: tests static symbol isolation, tentative globals,
 * and cross-TU linker set merging */
int shared_counter = 42;

struct SetEntryB {
    int id;
    int val;
};
static struct SetEntryB set_entry_b = { 2, 200 };
static struct SetEntryB const *const __set_my_items_b
    __attribute__((__section__("set_my_items"), __used__)) = &set_entry_b;

static int helper(int x) { return x * 5 + 4; }

int tu_b_compute(int x) {
    return helper(x);
}

extern void *calloc(unsigned long n, unsigned long sz);

struct CrossFwd {
    int     *ptr;
    unsigned tag;
};

struct CrossFwd *tu_b_make_cross(int val) {
    struct CrossFwd *c = (struct CrossFwd *)calloc(1, sizeof(*c));
    int *box = (int *)calloc(1, sizeof(int));
    *box = val;
    c->ptr = box;
    c->tag = 1u;
    return c;
}

int tu_b_read_cross(struct CrossFwd *c) {
    return *c->ptr;
}
"""

SK_HARNESS = r"""// sk:build wasm


fn sk_callback(x: i32, y: i32) -> i32 return x + y + 100


fn sk_force_gc(full: i32):
    if full != 0:
        gcCollectAll()
    else:
        gcCollect()


@entry
fn main(_: []Str) -> i32:
    rc = block unsafe break c_run_all_tests()

    if rc != 0:
        fatal("c_run_all_tests failed", rc)

    return 0
"""

C_STANDALONE = r"""
extern int strcmp(const char *a, const char *b);

int main(int argc, char **argv) {
    if (argc != 3) return 10;
    if (strcmp(argv[1], "alpha") != 0) return 11;
    if (strcmp(argv[2], "beta") != 0) return 12;
    return 0;
}
"""


def run(cmd, label):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write(f"FAIL [{label}]: rc={r.returncode}\n{r.stdout}{r.stderr}\n")
        sys.exit(1)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--shiton", required=True)
    p.add_argument("--libsk", required=True)
    p.add_argument("--skrun", required=True)
    p.add_argument("--clang", required=True)
    p.add_argument("--shiton-py")
    p.add_argument("--ragel")
    p.add_argument("--ragel-wasm")
    p.add_argument("--go-tool")
    p.add_argument("--wasi")
    p.add_argument("--mock-c")
    args = p.parse_args()

    with tempfile.TemporaryDirectory(prefix="shiton-cfront-") as tmp:
        a_c = os.path.join(tmp, "a.c")
        b_c = os.path.join(tmp, "b.c")
        h_sk = os.path.join(tmp, "harness.sk")
        mix_wasm = os.path.join(tmp, "mix.wasm")
        with open(a_c, "w") as f:
            f.write(C_TU_A)
        with open(b_c, "w") as f:
            f.write(C_TU_B)
        with open(h_sk, "w") as f:
            f.write(SK_HARNESS)

        run(
            [args.shiton, "cc", "--clang", args.clang, "-o", mix_wasm, args.libsk, h_sk, a_c, b_c],
            "compile multi-TU C+Shiton",
        )
        run([args.skrun, mix_wasm], "mix skrun normal")
        run([args.skrun, "-chaos", mix_wasm], "mix skrun chaos")
        run([args.skrun, "-chaos", "-chaos-inplace", mix_wasm], "mix skrun chaos-inplace")

        # c-pack -> .c.bast round-trip must produce identical wasm & pass chaos GC
        a_bast = os.path.join(tmp, "a.c.bast")
        b_bast = os.path.join(tmp, "b.c.bast")
        mix_bast_wasm = os.path.join(tmp, "mix_bast.wasm")
        run([args.shiton, "c-pack", args.clang, a_bast, a_c, "--", "--target=wasm32-unknown-unknown", "-Xclang", "-mlong-double-64"], "c-pack a.c")
        run([args.shiton, "c-pack", args.clang, b_bast, b_c, "--", "--target=wasm32-unknown-unknown", "-Xclang", "-mlong-double-64"], "c-pack b.c")
        run(
            [args.shiton, "cc", "-o", mix_bast_wasm, args.libsk, h_sk, a_bast, b_bast],
            "compile multi-TU .c.bast+Shiton",
        )
        run([args.skrun, mix_bast_wasm], "mix_bast skrun normal")
        run([args.skrun, "-chaos", mix_bast_wasm], "mix_bast skrun chaos")
        run([args.skrun, "-chaos", "-chaos-inplace", mix_bast_wasm], "mix_bast skrun chaos-inplace")

        # Standalone C main(argc, argv) with synthesized @entry
        s_c = os.path.join(tmp, "standalone.c")
        s_wasm = os.path.join(tmp, "standalone.wasm")
        with open(s_c, "w") as f:
            f.write(C_STANDALONE)
        run(
            [args.shiton, "cc", "--clang", args.clang, "-o", s_wasm, args.libsk, s_c],
            "compile standalone C main",
        )
        run([args.skrun, s_wasm, "alpha", "beta"], "standalone normal")
        run([args.skrun, "-chaos", s_wasm, "alpha", "beta"], "standalone chaos")
        run([args.skrun, "-chaos", "-chaos-inplace", s_wasm, "alpha", "beta"], "standalone chaos-inplace")


if __name__ == "__main__":
    main()
