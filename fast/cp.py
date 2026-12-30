"""Python side of the fast engine. Build with: g++ -O3 -march=native -ffast-math -std=c++20 -shared -fPIC -pthread lib.cpp -o libcp.so"""
import ctypes, os
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
L = ctypes.CDLL(os.path.join(HERE, "libcp.so"))
L.gen.restype = ctypes.c_long
F = 76
P = lambda a: a.ctypes.data_as(ctypes.c_void_p)


def load(path):
    d = np.load(path)
    return [d[f"arr_{i}"].astype(np.float32) for i in range(len(d.files))]


def flat(net):
    size = np.array([net[0].shape[0]] + [w.shape[1] for w in net[::2]], np.int32)
    return size, len(net) // 2, np.concatenate([a.ravel() for a in net]).astype(np.float32)


def play(net, games=100000, depth=0, top=5, seed=1, cards=2, threads=2):
    s, n, p = flat(net)
    out = np.zeros(games, np.uint8)
    L.play_net(P(s), n, P(p), depth, top, ctypes.c_long(games), ctypes.c_uint64(seed), cards, threads, P(out))
    return out.astype(float)


def gen(net, want, K=8, eps=.1, seed=1, threads=2):
    s, n, p = flat(net)
    X, y = np.zeros((want, F), np.float32), np.zeros(want, np.float32)
    k = L.gen(P(s), n, P(p), K, ctypes.c_float(eps), ctypes.c_long(want), ctypes.c_uint64(seed), threads, P(X), P(y))
    return X[:k], y[:k]


def show(a):
    return f"{a.mean():.2%} +/- {1.96 * a.std() / len(a) ** .5:.2%}"
