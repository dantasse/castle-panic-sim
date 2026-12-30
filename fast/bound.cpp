// A ceiling on perfect play. A player who knows the whole shuffle picks the best line, but pays a fee for what they
// know: each turn they pay (value of the turn that actually came) - (average value over every turn that could have come).
// The fee averages zero for anyone who doesn't peek, so no honest player can beat the average of the peeker's score.
// With a perfect value function the ceiling would be exact; the better the network, the tighter it gets.
#include "core.h"
#include <thread>
#include <atomic>
#include <unordered_map>
#include <map>
#include <string>
#include <cstdio>
struct Key { uint64_t a, b; bool operator==(const Key& o) const { return a == o.a && b == o.b; } };
struct KH { size_t operator()(const Key& k) const { return (k.a ^ (k.b * 0x9E3779B97F4A7C15ull)) * 0xBF58476D1CE4E5B9ull >> 7; } };
struct Capped {};
struct Solver {
    const Net& v; Rng r; long cap; long nodes = 0;
    // The scenario: which monster comes and which card is drawn, as fixed random numbers for each turn.
    double um[200][8], uc[200];
    std::unordered_map<Key, float, KH> memo;
    Solver(const Net& v, uint64_t seed, long cap) : v(v), r(seed), cap(cap) { for (int t = 0; t < 200; t++) { uc[t] = r.u(); for (int k = 0; k < 8; k++) um[t][k] = r.u(); } }
    static Key key(const State& s, int t) {
        uint64_t a = s.occ | (uint64_t)s.wall << 9, b = t; for (int i = 0; i < N; i++) a |= (uint64_t)s.typ[i] << (10 + 2 * i);
        for (int i = 0; i < 4; i++) a |= (uint64_t)s.pile[i] << (28 + 4 * i); for (int i = 0; i < C; i++) b = b << 2 | s.hand[i];       // 8+34 bits
        uint64_t d = 0; for (int i = 0; i < C; i++) d = d * 3 + s.deck[i]; return {a ^ d * 0x94D049BB133111EBull, b};
    }
    static int pick(const uint8_t* n, int tot, double u) { int k = (int)(u * tot), i = 0; while (k >= n[i]) k -= n[i++]; return i; }
    void nature(State& s, int t) {
        s.advance(); if (s.lost) return;
        for (int k = 0; s.npile && !s.lost; k++) if (!s.arrive(pick(s.pile, s.npile, um[t][k]))) break;
        if (s.over()) return; s.reshuffle(); if (s.ndeck) s.take(pick(s.deck, s.ndeck, uc[t]));
    }
    // s: card drawn, about to play. Returns best (result - fees) from here.
    float solve(const State& s, int t) {
        Key k = key(s, t); auto it = memo.find(k); if (it != memo.end()) return it->second;
        if (++nodes > cap) throw Capped{};
        Move m[40]; int n = legal(s, m); m[n++] = Move{}; float b = -1e9;
        for (int i = 0; i < n; i++) {
            State a = s; a.play(m[i]); if (a.won()) { b = std::max(b, 1.f); continue; }
            float e = backup(a, v); State x = a; nature(x, t); float q;
            if (x.over()) q = (x.won() ? 1.f : 0.f) - ((x.won() ? 1.f : 0.f) - e);
            else q = solve(x, t + 1) - (best(x, v) - e);
            b = std::max(b, q);
        }
        return memo[k] = b;
    }
};
int main(int ac, char** av) {
    FILE* f = fopen(av[1], "rb"); int L, sz[8]; fread(&L, 4, 1, f); fread(sz, 4, L + 1, f); Net v; v.size.assign(sz, sz + L + 1);
    for (int l = 0; l < L; l++) { v.W.emplace_back(sz[l] * sz[l + 1]); fread(v.W[l].data(), 4, v.W[l].size(), f); v.b.emplace_back(sz[l + 1]); fread(v.b[l].data(), 4, sz[l + 1], f); }
    int n = atoi(av[2]), th = atoi(av[3]); long cap = atol(av[4]); long seed0 = ac > 5 ? atol(av[5]) : 0; std::atomic<int> i{0}; std::vector<double> x(n), y(n); std::vector<long> nd(n); std::vector<std::thread> T_;
    for (int k = 0; k < th; k++) T_.emplace_back([&] { for (int j; (j = i++) < n;) {
        Solver s(v, seed0 + 77000 + j, cap); Rng r(seed0 + 5000000 + j); State g; g.deal(r); g.draw(r);
        try { x[j] = s.solve(g, 0); } catch (Capped) { x[j] = NAN; } y[j] = best(g, v); nd[j] = s.nodes; } });
    for (auto& t : T_) t.join();
    double a = 0, a2 = 0, c = 0, s0 = 0; long tot = 0, mx = 0; int m = 0; for (int j = 0; j < n; j++) { tot += nd[j]; mx = std::max(mx, nd[j]); if (std::isnan(x[j])) { c++; continue; } m++; a += x[j]; a2 += x[j] * x[j]; s0 += y[j]; }
    { double d=0,d2=0; for (int j=0;j<n;j++) if(!std::isnan(x[j])) { d+=x[j]-y[j]; d2+=(x[j]-y[j])*(x[j]-y[j]); } d/=m; printf("ceiling minus network estimate: %.2f%% +/- %.2f%%\n",100*d,196*sqrt((d2/m-d*d)/m)); }
    a /= m; printf("ceiling %.2f%% +/- %.2f%%  (network's own estimate %.2f%%)  nodes avg %ld max %ld  capped %.0f of %d\n", 100 * a, 196 * sqrt((a2 / m - a * a) / m), 100 * s0 / m, tot / n, mx, c, n);
}
