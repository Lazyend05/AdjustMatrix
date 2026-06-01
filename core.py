#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
core.py — 矩阵存储、工具函数、表达式解析器
无 GUI 依赖，可单独测试
"""

import re
from fractions import Fraction
import numpy as np
from scipy import linalg as la


def _parse_num(s):
    """解析单个数值, 支持分数形式 1/3, 2/7 等"""
    try:
        return float(Fraction(s))
    except (ValueError, ZeroDivisionError):
        return float(s)


# ============================================================
# 矩阵存储管理器
# ============================================================

class MatrixStore:
    """管理最多10个命名矩阵 (A-J), 跟踪内存使用"""
    NAMES = list('ABCDEFGHIJ')
    MAX_MB = 500

    def __init__(self):
        self._data = {}

    def exists(self, name):
        return name in self._data

    def get(self, name):
        return self._data.get(name)

    def set(self, name, arr):
        arr = np.asarray(arr, dtype=float)
        current = sum(m.nbytes for m in self._data.values())
        new_total = current + arr.nbytes
        if name in self._data:
            new_total -= self._data[name].nbytes
        new_mb = new_total / 1024 ** 2
        if new_mb > self.MAX_MB:
            raise MemoryError(
                f"内存超限 ({new_mb:.1f}MB > {self.MAX_MB}MB)，请先清理不需要的矩阵")
        self._data[name] = arr.copy()

    def delete(self, name):
        self._data.pop(name, None)

    def clear_all(self):
        self._data.clear()

    @property
    def memory_mb(self):
        return sum(m.nbytes for m in self._data.values()) / 1024 ** 2

    @property
    def info(self):
        r = []
        for name in self.NAMES:
            if name in self._data:
                m = self._data[name]
                r.append((name, True,
                          f"{m.shape[0]}\u00d7{m.shape[1]}",
                          f"{m.nbytes / 1024:.1f}KB"))
            else:
                r.append((name, False, "-", "-"))
        return r


# ============================================================
# 工具函数
# ============================================================

def parse_matrix(text):
    """从文本解析矩阵。行用换行分隔，列用空白分隔。"""
    text = text.strip()
    if not text:
        return None
    lines = [ln.strip() for ln in text.split('\n') if ln.strip()]
    rows = []
    for ln in lines:
        rows.append([_parse_num(x) for x in ln.split()])
    if not rows:
        return None
    ncols = len(rows[0])
    for i, row in enumerate(rows):
        if len(row) != ncols:
            raise ValueError(
                f"第{i + 1}行列数({len(row)})与第1行({ncols})不一致")
    return np.array(rows)


def fmt(mat, prec=6):
    """将矩阵格式化为文本"""
    return np.array2string(mat, precision=prec, suppress_small=True,
                           separator='  ', max_line_width=200)


def mat_to_text(mat):
    """矩阵 → 可编辑文本 (空格分隔, 换行分隔行)"""
    return '\n'.join(' '.join(str(x) for x in row) for row in mat)


# ============================================================
# 矩阵表达式解析器
# ============================================================

# 匹配"独立"的矩阵名: 前后都不是字母/数字/下划线/引号
_RE_STANDALONE = r'(?<![\w\'\.]){name}(?![\w\'\.])'

# 函数替换规则: (正则模式, 替换模板)
_FUNC_RULES = [
    (r'inv\(([A-Z])\)',  r"la.inv(_d['\1'])"),
    (r'T\(([A-Z])\)',    r"_d['\1'].T"),
    (r'det\(([A-Z])\)',  r"_det(_d['\1'])"),
    (r'rank\(([A-Z])\)', r"_rank(_d['\1'])"),
]


def evaluate_expr(expr, matrix_dict):
    """解析矩阵表达式, 返回计算结果 ndarray.

    支持: + - *  inv(X) T(X) det(X) rank(X)  ( )
    例: A*inv(P)*T(A)    A+B*C    det(A)
    """
    if not expr.strip():
        raise ValueError("表达式为空")

    # ---- 第0步: 检查引用的矩阵是否都存在 ----
    # 先剔除函数调用模式, 避免函数名/参数被误判为矩阵名
    check_expr = expr
    for fn in ('inv', 'T', 'det', 'rank'):
        check_expr = re.sub(fn + r'\([A-Z]\)', '', check_expr)
    refs = set(re.findall(_RE_STANDALONE.format(name='[A-Z]'), check_expr))
    for name in refs:
        if name not in matrix_dict:
            raise ValueError(f"矩阵 {name} 未定义")

    # ---- 第1步: 替换函数调用 inv(X) → la.inv(_d['X']) 等 ----
    for pat, repl in _FUNC_RULES:
        expr = re.sub(pat, repl, expr)

    # ---- 第2步: 替换独立的矩阵名 A → _d['A'] ----
    # 使用边界检查, 避免替换 _d['A'] 或 la.inv 内部的字母
    for name in sorted(refs, key=lambda x: -len(x)):
        expr = re.sub(_RE_STANDALONE.format(name=name),
                      f"_d['{name}']", expr)

    # ---- 第3步: 安全求值 ----
    ns = {
        '_d': matrix_dict,
        'la': la,
        'np': np,
        '_det': lambda m: np.array([[la.det(m)]]),
        '_rank': lambda m: np.array([[np.linalg.matrix_rank(m)]]),
    }
    return eval(expr, {"__builtins__": {}}, ns)


# ============================================================
# 自测
# ============================================================
if __name__ == '__main__':
    store = MatrixStore()
    store.set('A', np.array([[1, 2], [3, 4]]))
    store.set('B', np.array([[2, 0], [0, 1]]))
    store.set('C', np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1]]))

    tests = [
        "A+B",
        "A*B",
        "A*inv(B)*T(A)",
        "(A+B)*inv(B)",
        "det(A)",
        "det(C)*inv(C)",
        "rank(A)",
    ]
    for t in tests:
        try:
            r = evaluate_expr(t, store._data)
            print(f"  {t:30s} -> {r.shape}  OK")
        except Exception as e:
            print(f"  {t:30s} -> ERROR: {e}")
