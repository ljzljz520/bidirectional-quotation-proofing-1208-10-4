/* Pure-C bidirectional core (no Python headers), called via ctypes.

Faithful port of the rules in bidiproof/bidi.py:
PD3 base direction, X explicit embedding/override/isolate rules,
W1/W4-W7 weak rules, N1/N2 neutral rules, I2 implicit levels,
L1 whitespace reset and L2 level reorder.

The Python side passes precomputed Unicode bidi types as int arrays,
so this file contains no Unicode tables.
*/

#include <stdlib.h>
#include <string.h>

#define T_L 0
#define T_R 1
#define T_EN 2
#define T_ES 3
#define T_ET 4
#define T_AN 5
#define T_CS 6
#define T_BN 7
#define T_B 8
#define T_S 9
#define T_WS 10
#define T_ON 11
#define T_NSM 12

#define CP_LRE 0x202A
#define CP_RLE 0x202B
#define CP_PDF 0x202C
#define CP_LRO 0x202D
#define CP_RLO 0x202E
#define CP_LRI 0x2066
#define CP_RLI 0x2067
#define CP_FSI 0x2068
#define CP_PDI 0x2069
static int is_embed_or_iso(int cp) {
    return cp == CP_LRE || cp == CP_RLE || cp == CP_LRO ||
           cp == CP_RLO || cp == CP_LRI || cp == CP_RLI || cp == CP_FSI;
}
static int is_isolate_kind(int cp) {
    return cp == CP_LRI || cp == CP_RLI;
}
static int least_greater(int level, int rtl) {
    int cand = level + 1;
    if (rtl)
        return (cand % 2) ? cand : cand + 1;
    return (cand % 2 == 0) ? cand : cand + 1;
}

typedef struct { int level, override, is_iso; } Frame;

int bidi_base_direction(const int *cps, const int *types, int n) {
    int depth = 0, i;
    for (i = 0; i < n; i++) {
        int cp = cps[i];
        if (cp == CP_LRI || cp == CP_RLI || cp == CP_FSI) { depth++; continue; }
        if (cp == CP_PDI) { if (depth > 0) depth--; continue; }
        if (depth > 0) continue;
        if (types[i] == T_L) return 0;
        if (types[i] == T_R) return 1;
    }
    return 0;
}

static int prev_kept(const int *types, int n, int j) {
    int k = j - 1;
    while (k >= 0 && types[k] == T_BN) k--;
    return k;
}
static int next_kept(const int *types, int n, int j) {
    int k = j + 1;
    while (k < n && types[k] == T_BN) k++;
    return (k < n) ? k : -1;
}

/* out_levels/out_types are caller-provided buffers of length n. */
void bidi_resolve(const int *cps, const int *in_types, int n, int base,
                  int *out_levels, int *out_types) {
    int i;
    Frame stack[64];
    int *overrides = (int *)calloc((size_t)n, sizeof(int));
    int sp = 1;
    int overflow_iso = 0, overflow_emb = 0;
    int *levels = out_levels;
    int *types = out_types;
    if (!overrides) return;

    stack[0].level = base; stack[0].override = 0; stack[0].is_iso = 0;
    memcpy(types, in_types, sizeof(int) * (size_t)n);
    memset(levels, 0, sizeof(int) * (size_t)n);

    for (i = 0; i < n; i++) {
        int cp = cps[i];
        Frame top = stack[sp - 1];
        if (is_embed_or_iso(cp)) {
            int kind = cp;
            if (kind == CP_FSI) {
                int depth = 1, j, rtl = 1;
                for (j = i + 1; j < n; j++) {
                    int c2 = cps[j];
                    if (c2 == CP_LRI || c2 == CP_RLI || c2 == CP_FSI) depth++;
                    else if (c2 == CP_PDI) { depth--; if (depth == 0) break; }
                    else if (depth == 1) {
                        if (in_types[j] == T_R) { rtl = 1; break; }
                        if (in_types[j] == T_L) { rtl = 0; break; }
                    }
                }
                kind = rtl ? CP_RLI : CP_LRI;
            }
            int rtl = (kind == CP_RLE || kind == CP_RLO || kind == CP_RLI);
            int new_level = least_greater(top.level, rtl);
            int is_iso = is_isolate_kind(kind);
            if (sp < 62 && overflow_iso == 0 && overflow_emb == 0) {
                int ov = is_iso ? 0 : (kind == CP_RLO ? 2 :
                                       (kind == CP_LRO ? 1 : 0));
                stack[sp].level = new_level;
                stack[sp].override = ov;
                stack[sp].is_iso = is_iso;
                sp++;
                levels[i] = new_level;
            } else {
                if (is_iso) overflow_iso++; else overflow_emb++;
                levels[i] = top.level;
            }
            overrides[i] = 0;
            types[i] = T_BN;
        } else if (cp == CP_PDF) {
            types[i] = T_BN;
            if (top.is_iso) {
                levels[i] = top.level;
            } else if (overflow_emb) {
                overflow_emb--; levels[i] = top.level;
            } else if (sp > 1) {
                levels[i] = top.level; sp--;
            } else {
                levels[i] = top.level;
            }
        } else if (cp == CP_PDI) {
            types[i] = T_BN;
            if (overflow_iso) {
                overflow_iso--; levels[i] = top.level;
            } else if (sp > 1) {
                levels[i] = top.level;
                while (sp > 1 && !stack[sp - 1].is_iso) sp--;
                if (sp > 1) sp--;
            } else {
                levels[i] = top.level;
            }
        } else {
            levels[i] = top.level;
            overrides[i] = top.override;
        }
    }

    /* Apply override statuses after all X rules, matching the Python core. */
    for (i = 0; i < n; i++) {
        if (overrides[i] == 1) types[i] = T_L;
        else if (overrides[i] == 2) types[i] = T_R;
    }
    free(overrides);

    for (i = 0; i < n; i++) {
        if (types[i] == T_NSM) {
            int k = prev_kept(types, n, i);
            types[i] = (k >= 0) ? types[k] : (base % 2 ? T_R : T_L);
        }
    }
    for (i = 0; i < n; i++) {
        int t = types[i];
        if (t == T_ES || t == T_CS) {
            int p = prev_kept(types, n, i);
            int q = next_kept(types, n, i);
            if (p >= 0 && q >= 0) {
                if (t == T_ES && types[p] == T_EN && types[q] == T_EN)
                    types[i] = T_EN;
                else if (t == T_CS && types[p] == T_EN && types[q] == T_EN)
                    types[i] = T_EN;
                else if (t == T_CS && types[p] == T_AN && types[q] == T_AN)
                    types[i] = T_AN;
            }
        }
    }
    i = 0;
    while (i < n) {
        if (types[i] == T_ET) {
            int j = i, p, q;
            while (j < n && (types[j] == T_ET || types[j] == T_BN)) j++;
            p = prev_kept(types, n, i);
            q = (j < n) ? j : -1;
            if ((p >= 0 && types[p] == T_EN) ||
                (q >= 0 && types[q] == T_EN)) {
                int k;
                for (k = i; k < j; k++) if (types[k] == T_ET) types[k] = T_EN;
            }
            i = j;
        } else i++;
    }
    for (i = 0; i < n; i++) {
        int t = types[i];
        if (t == T_ES || t == T_ET || t == T_CS) {
            types[i] = T_ON;
        } else if (t == T_EN) {
            int p = prev_kept(types, n, i);
            if (p >= 0 && types[p] == T_L) types[i] = T_L;
        }
    }
    i = 0;
    while (i < n) {
        if (types[i] == T_ON || types[i] == T_WS ||
            types[i] == T_S || types[i] == T_B) {
            int j = i, p, q, ls = -1, rs = -1;
            while (j < n && (types[j] == T_ON || types[j] == T_WS ||
                             types[j] == T_S || types[j] == T_B ||
                             types[j] == T_BN)) j++;
            p = prev_kept(types, n, i);
            q = (j < n) ? j : -1;
            if (p >= 0) { if (types[p] == T_L) ls = 0; else if (types[p] == T_R) ls = 1; }
            if (q >= 0) { if (types[q] == T_L) rs = 0; else if (types[q] == T_R) rs = 1; }
            if (ls != -1 && ls == rs) {
                int enclosing = levels[p];
                int lvl = (ls == 0) ? enclosing :
                          ((enclosing % 2 == 0) ? enclosing + 1 : enclosing);
                int k;
                for (k = i; k < j; k++) if (types[k] != T_BN) levels[k] = lvl;
            }
            i = j;
        } else i++;
    }
    for (i = 0; i < n; i++)
        if (types[i] == T_ON || types[i] == T_WS ||
            types[i] == T_S || types[i] == T_B)
            levels[i] = base;
    for (i = 0; i < n; i++) {
        int t = types[i];
        if (t == T_BN) continue;
        if (t == T_EN || t == T_AN)
            levels[i] += (levels[i] % 2 == 0) ? 2 : 1;
        else if (levels[i] % 2 == 0) {
            if (t == T_R) levels[i] += 1;
        } else {
            if (t == T_L) levels[i] += 1;
        }
    }
    for (i = n - 1; i >= 0; i--) {
        if (types[i] == T_WS) levels[i] = base;
        else if (types[i] != T_BN) break;
    }
    for (i = 0; i < n; i++) {
        if (types[i] == T_S || types[i] == T_B) {
            int k;
            levels[i] = base;
            k = i - 1;
            while (k >= 0 && types[k] == T_WS) { levels[k] = base; k--; }
        }
    }
}

/* L2 reorder on [lo,hi); writes visual indices (excluding BN) into out,
   which must hold at least (hi-lo) ints. Returns count written. */
int bidi_reorder(const int *levels, const int *types, int lo, int hi,
                 int *work, int *out) {
    int base = (lo < hi) ? levels[lo] : 0;
    int count = 0, k, peak = 0, lvl;
    for (k = lo; k < hi; k++) if (types[k] != T_BN) out[count++] = k;
    if (count == 0) return 0;
    memcpy(work, levels, sizeof(int) * (size_t)hi);
    for (k = count - 1; k >= 0; k--) {
        int idx = out[k];
        if (types[idx] == T_WS) work[idx] = base;
        else if (types[idx] != T_BN) break;
    }
    for (k = 0; k < count; k++) if (work[out[k]] > peak) peak = work[out[k]];
    for (lvl = peak; lvl >= 1; lvl--) {
        int a = 0, m = count;
        while (a < m) {
            if (work[out[a]] < lvl) { a++; continue; }
            int b = a;
            while (b < m && work[out[b]] >= lvl) b++;
            int x = a, y = b - 1, tmp;
            while (x < y) { tmp = out[x]; out[x] = out[y]; out[y] = tmp; x++; y--; }
            a = b;
        }
    }
    return count;
}
