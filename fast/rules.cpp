// Search for the best short rule lists. A rule is "if CONDITIONS, do ACTION"; the first rule that applies is played.
//   ./rules search MAXLEN SECONDS_PER_LENGTH THREADS   |   ./rules eval GAMES < lists
#include "core.h"
#include <thread>
#include <atomic>
#include <string>
#include <cstdio>
#include <iostream>
#include <sstream>
#include <map>
#include <mutex>
#include <chrono>
using namespace std;
// Conditions, worked out once per turn as a bitmask.
enum { WALL_UP, WALL_DOWN, PILE_EMPTY, MORE_COMING, LEAD1, LEAD2, LEAD3, LEAD_FAR, CAN_LEAD, CANT_LEAD, TWO_IN_3, PAIR, HAVE_WALL, NC };
const char* CN[NC] = {"wall up", "wall down", "no more monsters to come", "more monsters to come", "leader on last space", "leader in last 2", "leader in last 3", "leader not in last 3",
    "can catch leader", "can't catch leader", "2+ monsters in last 3", "monster right behind leader", "Wall card in hand"};
enum Act { A_CATCH, A_WALL, A_BOOTLEAD, A_BOOTGOB, A_PASS };
struct Rule { uint8_t act = A_PASS, zone = 9, cls = 0, tgt = 0, tie = 0; uint16_t cond = 0;   // cls 0 any,1 exact,2 wild; tgt 0 closest,1 not the leader; tie 0 closest then exact, 1 exact then closest
    bool operator==(const Rule& o) const { return act == o.act && zone == o.zone && cls == o.cls && tgt == o.tgt && tie == o.tie && cond == o.cond; } };
typedef vector<Rule> List;
string name(const Rule& r) {
    string s;
    if (r.act == A_CATCH) { s = "catch "; s += r.tgt ? "a monster other than the leader" : "closest"; if (r.zone < 9) s += " in last " + to_string(r.zone); s += r.cls == 1 ? ", exact card only" : r.cls == 2 ? ", wild only" : r.tie ? ", exact card before closeness" : ", exact if possible"; }
    else s = r.act == A_WALL ? "rebuild wall" : r.act == A_BOOTLEAD ? "Boot leader" : r.act == A_BOOTGOB ? "Boot closest Goblin" : "pass";
    string c; for (int i = 0; i < NC; i++) if (r.cond >> i & 1) c += (c.empty() ? " IF " : " and ") + string(CN[i]);
    return s + c;
}
static Move act(const List& L, const State& s) {
    if (!s.occ) return Move{};
    int lead = s.lead(); uint16_t allhits = 0; for (int c = 0; c < 15; c++) if (s.hand[c]) allhits |= T.hits[c];
    bool cl = allhits >> lead & 1;
    uint32_t k = 1u << (s.wall ? WALL_UP : WALL_DOWN) | 1u << (s.npile ? MORE_COMING : PILE_EMPTY) | 1u << (cl ? CAN_LEAD : CANT_LEAD);
    if (lead >= 8) k |= 1 << LEAD1; if (lead >= 7) k |= 1 << LEAD2; k |= 1u << (lead >= 6 ? LEAD3 : LEAD_FAR);
    if (__builtin_popcount(s.occ >> 6) > 1) k |= 1 << TWO_IN_3; if (lead && s.occ >> (lead - 1) & 1) k |= 1 << PAIR; if (s.hand[WALL]) k |= 1 << HAVE_WALL;
    for (const Rule& r : L) {
        if ((k & r.cond) != r.cond) continue;
        if (r.act == A_PASS) return Move{};
        if (r.act == A_WALL) { if (s.hand[WALL] && !s.wall) return {WALLK, WALL, -1}; continue; }
        if (r.act == A_BOOTLEAD) { if (s.hand[BOOT]) return {BOOTK, BOOT, (int8_t)lead}; continue; }
        if (r.act == A_BOOTGOB) { if (s.hand[BOOT]) for (int p = lead; p >= 0; p--) if (s.occ >> p & 1 && !s.typ[p]) return {BOOTK, BOOT, (int8_t)p}; continue; }
        uint16_t t = s.occ & (511 << (9 - r.zone)); if (r.tgt) t &= ~(1 << lead);
        int bs = -1; Move b;
        for (int c = 0; c < 15; c++) if (s.hand[c] && !(r.cls == 1 && c >= 9) && !(r.cls == 2 && c < 9)) if (uint16_t h = T.hits[c] & t) {
            int p = 31 - __builtin_clz(h), ex = c < 9, sc = r.tie ? ex * 100 + p * 2 : p * 2 + ex; if (sc > bs) bs = sc, b = {CATCH, (int8_t)c, (int8_t)p}; }
        if (bs >= 0) return b;
    }
    return Move{};
}
static long wins(const List& L, long lo, long hi, uint64_t seed) {
    long w = 0; for (long g = lo; g < hi; g++) { Rng r(seed * 1000003 + g); State s; s.deal(r); while (!s.over()) { s.draw(r); s.play(act(L, s)); s.finish(r); } w += s.won(); } return w;
}
static double rate(const List& L, long n, uint64_t seed, int th) { atomic<long> w{0}; vector<thread> t; for (int i = 0; i < th; i++) t.emplace_back([&, i] { w += wins(L, i * n / th, (i + 1) * n / th, seed); }); for (auto& x : t) x.join(); return double(w) / n; }
static vector<Rule> pool() {
    vector<Rule> base, out;
    for (int z : {1, 2, 3, 4, 5, 9}) for (int tg : {0, 1}) { for (int c : {1, 2}) base.push_back({A_CATCH, (uint8_t)z, (uint8_t)c, (uint8_t)tg}); for (int t : {0, 1}) base.push_back({A_CATCH, (uint8_t)z, 0, (uint8_t)tg, (uint8_t)t}); }
    for (int a : {A_WALL, A_BOOTLEAD, A_BOOTGOB, A_PASS}) base.push_back({(uint8_t)a});
    vector<uint16_t> conds{0}; for (int i = 0; i < NC; i++) conds.push_back(1 << i);
    for (int i = 0; i < NC; i++) for (int j = i + 1; j < NC; j++) { if ((i == WALL_UP && j == WALL_DOWN) || (i == PILE_EMPTY && j == MORE_COMING) || (i >= LEAD1 && j <= LEAD_FAR) || (i == CAN_LEAD && j == CANT_LEAD)) continue; conds.push_back(1 << i | 1 << j); }
    for (auto& b : base) for (auto c : conds) { if (b.act == A_PASS && !c) continue; Rule r = b; r.cond = c; out.push_back(r); }
    return out;
}
// Race candidates: score all on few games, keep the best part, score those on more.
static vector<pair<double, List>> race(vector<List> c, int th, uint64_t seed) {
    vector<pair<double, List>> v; for (auto& l : c) v.push_back({0, l}); size_t keep = v.size();
    for (long n : {600L, 3000L, 15000L, 80000L, 400000L}) {
        atomic<size_t> i{0}; vector<thread> t;
        for (int k = 0; k < th; k++) t.emplace_back([&] { for (size_t j; (j = i++) < v.size();) v[j].first = double(wins(v[j].second, 0, n, seed)) / n; });
        for (auto& x : t) x.join();
        sort(v.begin(), v.end(), [](auto& a, auto& b) { return a.first > b.first; });
        keep = max<size_t>(n >= 80000 ? 4 : 12, n >= 15000 ? keep / 6 : keep / 8); if (v.size() > keep) v.resize(keep);
    }
    return v;
}
// Simulated annealing at a fixed length: change, move or replace a rule; keep it if better, or sometimes if a little worse.
static List anneal(List cur, const vector<Rule>& P, double secs, uint64_t seed) {
    Rng r(seed); auto t0 = chrono::steady_clock::now(); long n = 8000; vector<pair<double, List>> top; double cs = rate(cur, n, seed, 1); size_t steps = 0;
    vector<Rule> simple; for (auto& p : P) if (__builtin_popcount(p.cond) < 2) simple.push_back(p);
    for (;; steps++) {
        double el = chrono::duration<double>(chrono::steady_clock::now() - t0).count() / secs; if (el >= 1) break;
        double temp = .006 * (1 - el) * (1 - el) + .0003; if (steps % 400 == 0) { seed += 7; n = 8000 + (long)(40000 * el); cs = rate(cur, n, seed, 1); }
        List l = cur; int k = r.below(l.size()), w = r.below(10);
        for (int rep = r.below(3) == 0 ? 2 : 1; rep--; k = r.below(l.size()), w = r.below(10)) {
            if (w < 2) l[k] = simple[r.below(simple.size())]; else if (w < 3) l[k] = P[r.below(P.size())];
            else if (w < 5) { int j = r.below(l.size()); Rule x = l[k]; l.erase(l.begin() + k); l.insert(l.begin() + j, x); }
            else if (w < 8) { l[k].cond ^= 1 << r.below(NC); if (__builtin_popcount(l[k].cond) > 2) continue; }
            else if (l[k].act == A_CATCH) { int q = r.below(4); if (q == 0) l[k].zone = (uint8_t[]){1, 2, 3, 4, 5, 9}[r.below(6)]; else if (q == 1) l[k].cls = r.below(3); else if (q == 2) l[k].tgt ^= 1; else l[k].tie ^= 1; if (l[k].cls) l[k].tie = 0; }
            else l[k].act = 1 + r.below(4);
        }
        bool ok = true; for (auto& x : l) ok &= __builtin_popcount(x.cond) <= 2; if (!ok || l == cur) continue;
        double q = rate(l, n, seed, 1); if (q >= cs || r.u() < exp((q - cs) / temp)) { cur = l; cs = q; if (el > .3) top.push_back({q, l}); }
    }
    sort(top.begin(), top.end(), [](auto& a, auto& b) { return a.first > b.first; }); vector<List> c{cur}; for (auto& t : top) if (find(c.begin(), c.end(), t.second) == c.end()) { c.push_back(t.second); if (c.size() > 60) break; }
    vector<pair<double, List>> f; for (auto& l : c) f.push_back({rate(l, 60000, 31337, 1), l}); sort(f.begin(), f.end(), [](auto& a, auto& b) { return a.first > b.first; }); f.resize(min<size_t>(f.size(), 8));
    for (auto& x : f) x.first = rate(x.second, 600000, 4242, 1); return max_element(f.begin(), f.end(), [](auto& a, auto& b) { return a.first < b.first; })->second;
}
static void prune(List& l) { for (bool go = true; go;) { go = false; double b = rate(l, 400000, 555, 1); for (size_t i = 0; i < l.size() && !go; i++) for (int c = 0; c < NC; c++) if (l[i].cond >> c & 1) { List m = l; m[i].cond ^= 1 << c; if (rate(m, 400000, 555, 1) >= b - .0004) { l = m; go = true; break; } } } }
static void show(const List& l) { printf("== %zu rules: %.2f%% (fresh 2M games)\n", l.size(), 100 * rate(l, 2000000, 999, 1)); int i = 1; for (auto& r : l) printf("   %d. %s\n", i++, name(r).c_str()); printf("   #"); for (auto& r : l) printf(" %d,%d,%d,%d,%d,%d", r.act, r.zone, r.cls, r.tgt, r.tie, r.cond); printf("\n"); fflush(stdout); }
int main(int ac, char** av) {               // ./rules MINLEN MAXLEN SECONDS_PER_RUN SEED
    auto P = pool(); int lo = atoi(av[1]), hi = atoi(av[2]); double secs = atof(av[3]); uint64_t seed = atoi(av[4]);
    auto B = [](int c) { return (uint16_t)(1 << c); };
    List ours{{A_WALL, 9, 0, 0, 0, B(CANT_LEAD)}, {A_BOOTLEAD, 9, 0, 0, 0, (uint16_t)(B(WALL_DOWN) | B(LEAD1))}, {A_CATCH, 3, 0, 1, 1, B(WALL_UP)}, {A_CATCH, 3, 0, 0, 0, 0}, {A_CATCH, 9, 1, 0, 0, 0}, {A_CATCH, 9, 0, 0, 0, B(MORE_COMING)}, {A_BOOTGOB, 9, 0, 0, 0, B(CANT_LEAD)}};
    swap(ours[1].cond, ours[1].cond); show(ours);
    for (int len = lo; len <= hi; len++) {
        vector<List> starts; List a = ours; Rng r(seed + len); while ((int)a.size() > len) { double b = -1; List best; for (size_t i = 0; i < a.size(); i++) { List m = a; m.erase(m.begin() + i); double q = rate(m, 60000, 77, 1); if (q > b) b = q, best = m; } a = best; }
        while ((int)a.size() < len) a.insert(a.begin() + r.below(a.size() + 1), P[r.below(P.size())]);
        starts.push_back(a); List z; for (int i = 0; i < len; i++) z.push_back(P[r.below(P.size())]); z.back() = {A_CATCH, 9, 0, 0, 0, 0}; starts.push_back(z);
        List best; double bs = -1; for (auto& s : starts) { List l = anneal(s, P, secs, seed * 100 + len); double q = rate(l, 600000, 888, 1); if (q > bs) bs = q, best = l; }
        prune(best); show(best);
    }
}
