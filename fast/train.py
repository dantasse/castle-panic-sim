"""Value iteration: fit the network to its own one-turn look-ahead values, over and over.
    python train.py OUT.npz HIDDEN(e.g. 256,128) ITERATIONS POSITIONS [START.npz]"""
import os, sys, time
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
import cp
import model

out, hidden, iters, want = sys.argv[1], [int(x) for x in sys.argv[2].split(",")], int(sys.argv[3]), int(float(sys.argv[4]))
start = sys.argv[5] if len(sys.argv) > 5 else None
threads = int(os.environ.get("THREADS", "1"))
teacher = cp.load(start or os.path.join(cp.HERE, "..", "model.npz"))
rng = np.random.default_rng(1)
net = model.Net([a.copy() for a in teacher]) if start else model.Net.new([cp.F] + hidden + [1], rng)
for it in range(iters):
    t = time.time()
    X, y = cp.gen(teacher, want, K=8, eps=.12, seed=1000 + it, threads=threads)
    tg = time.time() - t
    frac = it / iters
    net.fit(X, y, 3 if it == 0 and not start else 1, rng, lr=(1e-3 if start or it else 2e-3) * (1 - frac) + 1e-4, batch=1024)
    teacher = [a.copy() for a in net.p]
    a = cp.play(teacher, 100000, seed=5, threads=threads)
    np.savez_compressed(out, *teacher)
    print(f"{hidden} it {it + 1}: {cp.show(a)}  gen {tg:.0f}s total {time.time() - t:.0f}s", flush=True)
