#include "core.h"
#include <thread>
#include <atomic>
static Net mknet(const int* size, int L, const float* p) {
    Net n; n.size.assign(size, size + L + 1);
    for (int l = 0; l < L; l++) { int k = size[l] * size[l + 1]; n.W.emplace_back(p, p + k); p += k; n.b.emplace_back(p, p + size[l + 1]); p += size[l + 1]; }
    return n;
}
template <class Fn> static void par(int threads, Fn fn) { std::vector<std::thread> t; for (int i = 0; i < threads; i++) t.emplace_back(fn, i); for (auto& x : t) x.join(); }
static float deep(const State& after, const Net& v, int top) {          // two turns ahead, checking the `top` plays at the inner turn
    float e = 0;
    float w = outcomes(after, [&](float p, const State& s) {
        Move m[40]; int n = legal(s, m); m[n++] = Move{};
        std::pair<float, int> q[40]; for (int i = 0; i < n; i++) { State a = s; a.play(m[i]); q[i] = {-v(a), i}; }
        int k = std::min(top, n); std::partial_sort(q, q + k, q + n);
        float b = 0; for (int i = 0; i < k; i++) { State a = s; a.play(m[q[i].second]); b = std::max(b, backup(a, v)); }
        e += p * b; });
    return e + w;
}
static Move choose(const State& s, const Net& v, int depth, int top) {
    Move m[40]; int n = legal(s, m); m[n++] = Move{};
    std::pair<float, int> q[40]; for (int i = 0; i < n; i++) { State a = s; a.play(m[i]); q[i] = {-v(a), i}; }
    std::sort(q, q + n); if (depth == 0 || n == 1) return m[q[0].second];
    int k = std::min(n, top); for (int i = 0; i < k; i++) { State a = s; a.play(m[q[i].second]); q[i].first = -backup(a, v); }
    std::sort(q, q + k); if (depth == 1) return m[q[0].second];
    k = std::min(k, 3); while (k > 1 && q[k - 1].first - q[0].first > .06f) k--;       // clearly worse plays need no deeper look
    if (k == 1) return m[q[0].second];
    for (int i = 0; i < k; i++) { State a = s; a.play(m[q[i].second]); q[i].first = -deep(a, v, 2); }
    return m[std::min_element(q, q + k)->second];
}
extern "C" {
// Wins per game (0/1) into out.
void play_net(const int* size, int L, const float* p, int depth, int top, long games, uint64_t seed, int cards, int threads, uint8_t* out) {
    Net v = mknet(size, L, p); std::atomic<long> next{0};
    par(threads, [&](int) { for (long g; (g = next++) < games;) { Rng r(seed * 1000003 + g); State s; s.deal(r, cards);
        while (!s.over()) { s.draw(r); s.play(choose(s, v, depth, top)); s.finish(r); } out[g] = s.won(); } });
}
// Self-play positions (after a play). y = mean over K sampled next turns of the best next value (K>0),
// exact one-turn look-ahead (K<0) or the game's result (K=0).
long gen(const int* size, int L, const float* p, int K, float eps, long want, uint64_t seed, int threads, float* X, float* y) {
    Net v = mknet(size, L, p); std::atomic<long> game{0}, at{0};
    par(threads, [&](int) {
        for (;;) {
            if (at >= want) return;
            Rng r(seed * 1000003 + game++); State s; s.deal(r, 1 + r.below(4));
            int dev = K ? -1 : r.below(16); bool keep = K || dev == 0; int t = 0; std::vector<long> rows;
            while (!s.over()) {
                t++; s.draw(r); Move m[40]; int n = legal(s, m); Move c; 
                if (K ? r.u() < eps : (!keep && t >= dev)) { c = (n && r.below(8)) ? m[r.below(n)] : Move{}; keep = true; }
                else best(s, v, &c);
                s.play(c); if (s.won()) break;
                if (keep) { long i = at++; if (i >= want) return; features(s, X + i * F);
                    if (K > 0) { double e = 0; for (int k = 0; k < K; k++) { State u = s; u.finish(r); if (u.over()) e += u.won(); else { u.draw(r); e += best(u, v); } } y[i] = e / K; }
                    else if (K < 0) y[i] = backup(s, v); else rows.push_back(i); }
                s.finish(r);
            }
            for (long i : rows) y[i] = s.won();
        } });
    return std::min(want, at.load());
}
// How much would looking one turn further change the odds? Follows the depth-`d` player and, at a sample of turns,
// adds up (value of the deeper choice) - (value of this player's choice), both judged by the deeper search.
void regret(const int* size, int L, const float* p, int d, long games, uint64_t seed, int every, int threads, double* out) {
    Net v = mknet(size, L, p); std::atomic<long> next{0};
    par(threads, [&](int) { for (long g; (g = next++) < games;) { Rng r(seed * 1000003 + g); State s; s.deal(r); double e = 0; Rng z(seed + 99 + g);
        while (!s.over()) { s.draw(r); Move c = choose(s, v, d, 5);
            if (z.below(every) == 0) { Move m[40]; int n = legal(s, m); m[n++] = Move{}; std::pair<float, int> q[40]; for (int i = 0; i < n; i++) { State a = s; a.play(m[i]); q[i] = {-(d ? backup(a, v) : v(a)), i}; }
                std::sort(q, q + n); float b = -1, mine = 0; auto Q = [&](const Move& x) { State a = s; a.play(x); return d ? deep(a, v, 3) : backup(a, v); };
                mine = Q(c); b = mine; for (int i = 0; i < std::min(n, 4); i++) if (!(m[q[i].second] == c) && q[i].first - q[0].first < .08f) b = std::max(b, Q(m[q[i].second])); e += (b - mine) * every; }
            s.play(c); s.finish(r); } out[g] = e; } });
}
}
