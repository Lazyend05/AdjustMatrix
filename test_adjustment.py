#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Three adjustment model test cases"""
import numpy as np
from scipy import linalg as la


def test_indirect():
    """Triangle angle adjustment: 3 obs, 2 params"""
    print("=" * 50)
    print("Test 1: Indirect Adjustment")
    A = np.array([[1, 0], [0, 1], [-1, -1]])
    # 化算后观测值: L0=[60,60,60], l = L - L0  (A*X + V = l)
    l = np.array([[-1], [1], [-1]])
    P = np.eye(3)
    n, t = 3, 2
    N = A.T @ P @ A
    U = A.T @ P @ l
    dX = la.solve(N, U)          # 参数改正数
    V = A @ dX - l               # 残差
    VTPV = (V.T @ P @ V).item()
    s0 = np.sqrt(VTPV / (n - t))
    Qxx = la.inv(N)
    pstd = s0 * np.sqrt(np.diag(Qxx))

    print("A="); print(A)
    print("l (reduced obs) ="); print(l)
    print("N=ATPA="); print(N)
    print("U=ATPl="); print(U)
    print("dX="); print(dX)
    print("V="); print(V)
    print(f"VTPV={VTPV:.6f}  sigma0={s0:.6f}")
    print("Qxx="); print(Qxx)
    print(f"sigma_X={pstd}")

    assert abs(s0 - 0.577350) < 0.001, f"s0={s0}"
    assert abs(VTPV - 0.333333) < 0.001, f"VTPV={VTPV}"
    assert abs(dX[0, 0] - (-2/3)) < 0.001, f"dX[0]={dX[0,0]}"
    assert abs(dX[1, 0] - 4/3) < 0.001, f"dX[1]={dX[1,0]}"
    print("PASS\n")


def test_conditional():
    """Level loop closure: 3 obs, 1 condition"""
    print("=" * 50)
    print("Test 2: Conditional Adjustment")
    A = np.array([[1, 1, 1]])
    W = np.array([[0.1]])
    P = np.eye(3)
    n, r = 3, 1
    Q = la.inv(P)
    Naa = A @ Q @ A.T
    K = -la.solve(Naa, W)
    V = Q @ A.T @ K
    VTPV = (V.T @ P @ V).item()
    s0 = np.sqrt(VTPV / r) if r > 0 else float('nan')
    Qvv = Q @ A.T @ la.inv(Naa) @ A @ Q
    vstd = s0 * np.sqrt(np.diag(Qvv))

    print("A="); print(A)
    print("W="); print(W)
    print("Naa=AQAT="); print(Naa)
    print("K="); print(K)
    print("V="); print(V)
    print(f"VTPV={VTPV:.6f}  sigma0={s0:.6f}")
    print(f"sigma_V={vstd}")

    assert abs(s0 - 0.057735) < 0.0001, f"s0={s0}"
    assert abs(VTPV - 0.003333) < 0.0001, f"VTPV={VTPV}"
    assert abs(K[0, 0] - (-0.03333)) < 0.0001, f"K={K[0,0]}"
    print("PASS\n")


def test_cond_param():
    """Conditional with params (user's data): n=3, c=2, u=1, fr=1"""
    print("=" * 50)
    print("Test 3: Cond w/ Parameters")
    A = np.array([[373, 247.4, -445], [123.7, 186.5, 0]])
    B = np.array([[0], [-1]])
    W = np.array([[577.69], [0]])
    P = np.diag([1, 1, 0.25])
    c, n, u = A.shape[0], A.shape[1], B.shape[1]
    fr = c - u
    Q = la.inv(P)
    Naa = A @ Q @ A.T
    M = np.zeros((c + u, c + u))
    M[:c, :c] = Naa; M[:c, c:] = B; M[c:, :c] = B.T
    rhs = np.zeros((c + u, 1))
    rhs[:c, 0] = -W.flatten()
    sol = la.solve(M, rhs)
    K = sol[:c].reshape(-1, 1); dX = sol[c:].reshape(-1, 1)
    V = Q @ A.T @ K
    VTPV = (V.T @ P @ V).item()
    s0 = np.sqrt(VTPV / fr) if fr > 0 else float('nan')
    Qxx = la.inv(B.T @ la.solve(Naa, B))
    pstd = s0 * np.sqrt(np.diag(Qxx))

    print(f"A({A.shape}) B({B.shape}) W({W.shape})")
    print(f"Naa=\n{Naa}")
    print(f"M=\n{M}")
    print(f"K=\n{K}")
    print(f"dX=\n{dX}")
    print(f"V=\n{V}")
    print(f"VTPV={VTPV:.6f}  sigma0={s0:.6f}")
    print(f"Qxx=\n{Qxx}")
    print(f"sigma_X={pstd}")

    assert Qxx.item() > 0, f"Qxx negative! {Qxx}"
    assert abs(pstd[0] - 118.137) < 0.1, f"param_std={pstd[0]}"
    assert abs(s0 - 0.5799) < 0.01, f"s0={s0}"  # VTPV=0.336, fr=1
    assert abs(VTPV - 0.336269) < 0.001, f"VTPV={VTPV}"
    print("PASS\n")


if __name__ == '__main__':
    test_indirect()
    test_conditional()
    test_cond_param()
    print("All 3 tests passed!")
