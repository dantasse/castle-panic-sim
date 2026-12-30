// Fast 2-player My First Castle Panic. Hands are pooled, since players can always ask for help.
#pragma once
#include <cstdint>
#include <cstring>
#include <cmath>
#include <vector>
#include <algorithm>
constexpr int N = 9, C = 17, WALL = 15, BOOT = 16, F = 76;
enum { GOB, SHO, RUN, MAR };
// Card order matches model.py: color*3+shape (red, green, blue; circle, square, triangle), then
// red/green/blue hero, any-color circle/square/triangle, Wall, Boot.
constexpr int SPACE_COLOR[N] = {0, 1, 2, 1, 2, 0, 2, 0, 1};
constexpr int SPACE_SHAPE[N] = {2, 0, 1, 2, 0, 1, 2, 0, 1};
struct Tables {
    uint16_t hits[C]; int reach[C]; uint8_t copies[C];
    Tables() {
        for (int c = 0; c < C; c++) {
            hits[c] = 0;
            for (int p = 0; p < N; p++) {
                bool h = c < 9 ? (SPACE_COLOR[p] * 3 + SPACE_SHAPE[p] == c) : c < 12 ? SPACE_COLOR[p] == c - 9 : c < 15 ? SPACE_SHAPE[p] == c - 12 : false;
                if (h) hits[c] |= 1 << p;
            }
            reach[c] = __builtin_popcount(hits[c]);
            copies[c] = c < 9 ? 2 : 1;
        }
    }
};
inline const Tables T;
struct Rng {
    uint64_t s;
    explicit Rng(uint64_t x) : s(x * 0x9E3779B97F4A7C15ull + 0x1234567) { next(); next(); }
    uint64_t next() { uint64_t z = (s += 0x9E3779B97F4A7C15ull); z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull; z = (z ^ (z >> 27)) * 0x94D049BB133111EBull; return z ^ (z >> 31); }
    int below(int n) { return (int)(((next() >> 32) * (uint64_t)n) >> 32); }
    double u() { return (next() >> 11) * 0x1.0p-53; }
};
enum Kind : int8_t { PASS, CATCH, BOOTK, WALLK };
struct Move { Kind kind = PASS; int8_t card = -1, pos = -1; bool operator==(const Move& o) const { return kind == o.kind && card == o.card && pos == o.pos; } };
struct State {
    uint16_t occ = 7; uint8_t typ[N] = {}; bool wall = true, lost = false;
    uint8_t pile[4] = {7, 2, 2, 2}, npile = 13;
    uint8_t hand[C] = {}, deck[C], disc[C] = {}, ndeck = 26, nhand = 0;
    State() { memcpy(deck, T.copies, C); }
    bool won() const { return !lost && !occ && !npile; }
    bool over() const { return lost || (!occ && !npile); }
    int lead() const { return 31 - __builtin_clz(occ); }
    void reshuffle() { if (!ndeck) { memcpy(deck, disc, C); memset(disc, 0, C); for (int i = 0; i < C; i++) ndeck += deck[i]; } }
    void take(int c) { deck[c]--; ndeck--; hand[c]++; nhand++; }
    void draw(Rng& r) {
        reshuffle(); if (!ndeck) return;
        int k = r.below(ndeck), c = 0; while (k >= deck[c]) k -= deck[c++];
        take(c);
    }
    void play(const Move& m) {
        if (m.kind == PASS) return;
        hand[m.card]--; nhand--; disc[m.card]++;
        if (m.kind == WALLK) wall = true;
        else { occ &= ~(1 << m.pos); if (m.kind == BOOTK) { pile[typ[m.pos]]++; npile++; } typ[m.pos] = 0; }
    }
    void hit() { if (wall) wall = false; else lost = true; }
    void advance() {
        bool h = occ >> (N - 1) & 1;
        memmove(typ + 1, typ, N - 1); typ[0] = 0; occ = (occ << 1) & 511;
        if (h) hit();
    }
    // Put one specific monster on the board. Returns true if another must follow (Marcher).
    bool arrive(int t) {
        pile[t]--; npile--;
        if (t == RUN && occ) { int p = lead() + 1; if (p == N) hit(); else { occ |= 1 << p; typ[p] = t; } return false; }
        occ |= 1; typ[0] = t;
        if (t == SHO || t == MAR) advance();
        return t == MAR;
    }
    void spawn(Rng& r) { while (npile && !lost) { int k = r.below(npile), t = 0; while (k >= pile[t]) k -= pile[t++]; if (!arrive(t)) return; } }
    void finish(Rng& r) { if (!over()) advance(); if (!lost) spawn(r); }
    void deal(Rng& r, int cards = 2) { for (int i = 0; i < cards; i++) draw(r); }
};
inline int legal(const State& s, Move* out) {       // no pass
    int n = 0;
    for (int c = 0; c < 15; c++) if (s.hand[c]) for (uint16_t h = T.hits[c] & s.occ; h; h &= h - 1) out[n++] = {CATCH, (int8_t)c, (int8_t)__builtin_ctz(h)};
    if (s.hand[WALL] && !s.wall) out[n++] = {WALLK, WALL, -1};
    if (s.hand[BOOT]) for (uint16_t h = s.occ; h; h &= h - 1) out[n++] = {BOOTK, BOOT, (int8_t)__builtin_ctz(h)};
    return n;
}
inline void features(const State& s, float* f) {
    memset(f, 0, F * sizeof(float));
    for (int p = 0; p < N; p++) if (s.occ >> p & 1) { f[p] = 1; if (s.typ[p]) f[N + p] = 1; }
    f[18] = s.wall;
    for (int i = 0; i < 4; i++) f[19 + i] = s.pile[i] / 3.f;
    for (int i = 0; i < C; i++) { f[23 + i] = s.hand[i]; f[40 + i] = s.deck[i]; }
    for (int c = 0; c < 15; c++) if (s.hand[c]) { float w = s.hand[c] * .5f;
        for (uint16_t h = T.hits[c]; h; h &= h - 1) { int q = __builtin_ctz(h);
            for (int p = 0; p < q; p++) if (s.occ >> p & 1) { f[57 + p] += w; f[66 + q - p - 1] += w; } } }
    f[74] = s.npile / 10.f; f[75] = s.nhand / 5.f;
}
struct Net {
    std::vector<int> size; std::vector<std::vector<float>> W, b;       // W[i]: size[i] x size[i+1]
    float raw(const float* x) const {
        alignas(64) float a[1024], z[1024]; int L = (int)W.size();
        const float* in = x;
        for (int l = 0; l < L; l++) {
            int n = size[l], m = size[l + 1]; const float* w = W[l].data();
            float* o = l & 1 ? a : z;
            if (m == 1) { float t = b[l][0]; for (int i = 0; i < n; i++) t += in[i] * w[i]; return t; }
            memcpy(o, b[l].data(), m * sizeof(float));
            for (int i = 0; i < n; i++) if (float v = in[i]; v != 0) { const float* r = w + i * m; for (int j = 0; j < m; j++) o[j] += v * r[j]; }
            for (int j = 0; j < m; j++) o[j] = o[j] > 0 ? o[j] : 0;
            in = o;
        }
        return 0;
    }
    float operator()(const State& after) const {
        if (after.lost) return 0; if (after.won()) return 1;
        float f[F]; features(after, f); return 1 / (1 + std::exp(-raw(f)));
    }
};
// Value of the best play from a position where the card has been drawn.
template <class V> float best(const State& s, const V& v, Move* pick = nullptr) {
    Move m[40]; int n = legal(s, m); m[n++] = Move{};
    float b = -1;
    for (int i = 0; i < n; i++) { State a = s; a.play(m[i]); float q = v(a); if (q > b) { b = q; if (pick) *pick = m[i]; } }
    return b;
}
// Every way the turn can end and the next card can come, with exact odds. fn(prob, state) sees states that aren't over.
// Returns the probability already won.
template <class Fn> float outcomes(const State& after, Fn&& fn) {
    if (after.won()) return 1;
    State s = after; s.advance(); if (s.lost) return 0;
    float won = 0;
    auto cards = [&](State& t, float p) {
        if (t.lost) return; if (t.won()) { won += p; return; }
        t.reshuffle(); if (!t.ndeck) { fn(p, t); return; }
        for (int c = 0; c < C; c++) if (t.deck[c]) { State u = t; u.take(c); fn(p * t.deck[c] / t.ndeck, u); }
    };
    auto mon = [&](auto& self, const State& t, float p) -> void {
        for (int k = 0; k < 4; k++) if (t.pile[k]) { State u = t; float q = p * t.pile[k] / t.npile; bool more = u.arrive(k); if (more && !u.lost && u.npile) self(self, u, q); else cards(u, q); }
    };
    if (s.npile) mon(mon, s, 1); else cards(s, 1);
    return won;
}
template <class V> float backup(const State& after, const V& v) {      // one exact turn of look-ahead
    float e = 0; float w = outcomes(after, [&](float p, const State& s) { e += p * best(s, v); });
    return e + w;
}
