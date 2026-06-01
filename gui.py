#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gui.py — 矩阵计算器 GUI (矩阵管理 / 运算 / 平差)
依赖: core.py
"""

import datetime
import glob
import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from tkinter.scrolledtext import ScrolledText
import numpy as np
from scipy import linalg as la

from core import (MatrixStore, parse_matrix, fmt, mat_to_text,
                  evaluate_expr)


# ============================================================
# 悬浮提示
# ============================================================

class ToolTip:
    """鼠标悬浮时显示矩阵内容预览"""

    def __init__(self, widget, get_text):
        self.widget = widget
        self.get_text = get_text
        self.tw = None
        widget.bind('<Enter>', self._enter)
        widget.bind('<Leave>', self._leave)

    def _enter(self, e):
        text = self.get_text()
        if text is None:
            return
        self.tw = tk.Toplevel(self.widget)
        self.tw.wm_overrideredirect(True)
        x = self.widget.winfo_rootx() + 15
        y = self.widget.winfo_rooty() + 25
        self.tw.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tw, text=text, justify=tk.LEFT, background="#ffffe0",
                 relief=tk.SOLID, borderwidth=1,
                 font=('Consolas', 9)).pack()

    def _leave(self, e):
        if self.tw:
            self.tw.destroy()
            self.tw = None


# ============================================================
# 主应用
# ============================================================

class App:
    def __init__(self):
        self.store = MatrixStore()
        self.calc_result = None

        self._init_cache()

        self.root = tk.Tk()
        self.root.title("矩阵计算器 — 测量平差")
        self.root.geometry("1150x850")
        self.root.minsize(950, 680)
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)

        self.nb = ttk.Notebook(self.root)
        self.nb.grid(row=0, column=0, sticky="nsew", padx=5, pady=(5, 0))

        self._tab_manager()
        self._tab_calculator()
        self._tab_indirect()
        self._tab_conditional()
        self._tab_cond_param()

        self.status = tk.StringVar(
            value="就绪 — 在「矩阵管理」中创建矩阵开始使用")
        ttk.Label(self.root, textvariable=self.status, relief=tk.SUNKEN,
                  anchor=tk.W, padding=(5, 2)).grid(
            row=1, column=0, sticky="ew")

        # 必须在所有控件创建之后才能 restore（需要 mgr_tree, status 等）
        self._check_restore()

    # ============================================================
    # 缓存
    # ============================================================

    def _init_cache(self):
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        base = os.path.dirname(os.path.abspath(__file__))
        self.cache_dir = os.path.join(base, f"cache_{ts}")
        os.makedirs(self.cache_dir, exist_ok=True)

    def _cache_save(self, name, matrix):
        path = os.path.join(self.cache_dir, f"{name}.txt")
        np.savetxt(path, matrix, fmt='%.8g')

    def _cache_load(self, cache_dir):
        count = 0
        for name in self.store.NAMES:
            path = os.path.join(cache_dir, f"{name}.txt")
            if os.path.exists(path):
                try:
                    mat = np.loadtxt(path, ndmin=2)
                    self.store.set(name, mat)
                    count += 1
                except Exception:
                    pass
        return count

    def _check_restore(self):
        base = os.path.dirname(os.path.abspath(__file__))
        dirs = sorted(glob.glob(os.path.join(base, "cache_*")),
                      key=os.path.getmtime, reverse=True)
        if not dirs:
            return
        candidates = [d for d in dirs
                      if os.path.basename(d) != os.path.basename(self.cache_dir)]
        if not candidates:
            return
        latest = candidates[0]
        files = sorted(f.replace('.txt', '') for f in os.listdir(latest)
                       if f.endswith('.txt'))
        if not files:
            return
        ts = os.path.basename(latest).replace('cache_', '')
        if messagebox.askyesno("恢复矩阵",
                               f"检测到上次缓存 ({ts}):\n"
                               f"{', '.join(files)}\n\n"
                               f"是否恢复这些矩阵？"):
            count = self._cache_load(latest)
            if count > 0:
                self._refresh_all()
                self.status.set(f"从 {ts} 恢复了 {count} 个矩阵")

    # ============================================================
    # Tab 1: 矩阵管理
    # ============================================================

    def _tab_manager(self):
        tab = ttk.Frame(self.nb, padding=10)
        self.nb.add(tab, text="矩阵管理")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(2, weight=1)

        mf = ttk.Frame(tab)
        mf.grid(row=0, column=0, sticky="ew", pady=(0, 5))
        ttk.Label(mf, text="内存:").pack(side=tk.LEFT)
        self.mem_bar = ttk.Progressbar(mf, length=200, mode='determinate')
        self.mem_bar.pack(side=tk.LEFT, padx=5)
        self.mem_label = ttk.Label(mf, text="0 / 500 MB")
        self.mem_label.pack(side=tk.LEFT)

        cols = ('name', 'dims', 'size')
        self.mgr_tree = ttk.Treeview(
            tab, columns=cols, show='headings', height=10)
        self.mgr_tree.heading('name', text='名称')
        self.mgr_tree.heading('dims', text='维度')
        self.mgr_tree.heading('size', text='大小')
        self.mgr_tree.column('name', width=60, anchor='center')
        self.mgr_tree.column('dims', width=80, anchor='center')
        self.mgr_tree.column('size', width=80, anchor='center')
        self.mgr_tree.grid(row=1, column=0, sticky="ew", pady=(0, 5))
        self.mgr_tree.bind('<<TreeviewSelect>>', self._on_mgr_select)

        ef = ttk.LabelFrame(tab, text="编辑矩阵", padding=8)
        ef.grid(row=2, column=0, sticky="nsew")
        ef.columnconfigure(0, weight=1)
        ef.rowconfigure(1, weight=1)

        ctrl = ttk.Frame(ef)
        ctrl.grid(row=0, column=0, sticky="ew", pady=(0, 5))

        self.mgr_text = tk.Text(ef, height=8, width=80)
        ttk.Button(ctrl, text="导入txt", width=7,
                   command=lambda w=self.mgr_text: self._import_txt(w)
                   ).pack(side=tk.LEFT, padx=(0, 5))
        ttk.Label(ctrl, text="行:").pack(side=tk.LEFT)
        self.mgr_rows = ttk.Spinbox(ctrl, from_=1, to=50, width=4)
        self.mgr_rows.pack(side=tk.LEFT, padx=2)
        self.mgr_rows.set(3)
        ttk.Label(ctrl, text="列:").pack(side=tk.LEFT, padx=(5, 0))
        self.mgr_cols = ttk.Spinbox(ctrl, from_=1, to=50, width=4)
        self.mgr_cols.pack(side=tk.LEFT, padx=2)
        self.mgr_cols.set(3)
        ttk.Button(ctrl, text="生成", width=5,
                   command=lambda w=self.mgr_text, r=self.mgr_rows,
                          c=self.mgr_cols: self._gen_template(w, r, c)
                   ).pack(side=tk.LEFT, padx=(5, 0))

        ttk.Label(ctrl, text="保存到:").pack(side=tk.LEFT, padx=(15, 0))
        self.mgr_target = ttk.Combobox(
            ctrl, values=self.store.NAMES, state='readonly', width=3)
        self.mgr_target.pack(side=tk.LEFT, padx=2)
        ttk.Button(ctrl, text="保存", width=5,
                   command=self._mgr_save).pack(side=tk.LEFT, padx=2)
        ttk.Button(ctrl, text="清空槽位", width=7,
                   command=self._mgr_delete).pack(side=tk.RIGHT, padx=2)
        ttk.Button(ctrl, text="清空全部", width=7,
                   command=self._mgr_clear_all).pack(side=tk.RIGHT, padx=2)

        self.mgr_text.grid(row=1, column=0, sticky="nsew")
        self._refresh_manager()

    def _on_mgr_select(self, event):
        sel = self.mgr_tree.selection()
        if not sel:
            return
        name = self.mgr_tree.item(sel[0], 'values')[0]
        self.mgr_target.set(name)
        mat = self.store.get(name)
        if mat is not None:
            self.mgr_text.delete('1.0', tk.END)
            self.mgr_text.insert('1.0', mat_to_text(mat))
            self.mgr_rows.set(str(mat.shape[0]))
            self.mgr_cols.set(str(mat.shape[1]))
        else:
            self.mgr_text.delete('1.0', tk.END)
            self.mgr_rows.set(3)
            self.mgr_cols.set(3)

    def _mgr_save(self):
        name = self.mgr_target.get()
        if not name:
            return
        try:
            mat = parse_matrix(self.mgr_text.get('1.0', tk.END))
            if mat is None:
                messagebox.showwarning("为空", "请输入矩阵数据")
                return
            self.store.set(name, mat)
            self._cache_save(name, mat)
            self._refresh_all()
            self.status.set(
                f"矩阵 {name} 已保存 ({mat.shape[0]}\u00d7{mat.shape[1]})")
        except MemoryError as e:
            messagebox.showerror("内存不足", str(e))
        except ValueError as e:
            messagebox.showerror("格式错误", str(e))

    def _mgr_delete(self):
        name = self.mgr_target.get()
        if name and self.store.exists(name):
            self.store.delete(name)
            self.mgr_text.delete('1.0', tk.END)
            self._refresh_all()
            self.status.set(f"矩阵 {name} 已清空")

    def _mgr_clear_all(self):
        if messagebox.askyesno("确认", "清空全部10个矩阵？"):
            self.store.clear_all()
            self.mgr_text.delete('1.0', tk.END)
            self.calc_result = None
            self._refresh_all()
            self.status.set("全部矩阵已清空")

    def _refresh_manager(self):
        self.mgr_tree.delete(*self.mgr_tree.get_children())
        for name, defined, dims, sz in self.store.info:
            tag = 'defined' if defined else 'empty'
            self.mgr_tree.insert(
                '', 'end', values=(name, dims, sz), tags=(tag,))
        self.mgr_tree.tag_configure('defined', background='#e8f5e9')
        self.mgr_tree.tag_configure('empty', background='#f5f5f5')
        mb = self.store.memory_mb
        self.mem_bar['value'] = min(mb / MatrixStore.MAX_MB * 100, 100)
        self.mem_label['text'] = f"{mb:.1f} / {MatrixStore.MAX_MB} MB"

    # ============================================================
    # Tab 2: 矩阵运算 (表达式输入)
    # ============================================================

    def _tab_calculator(self):
        tab = ttk.Frame(self.nb, padding=10)
        self.nb.add(tab, text="矩阵运算")
        tab.columnconfigure(0, weight=1)

        # 表达式输入
        ef = ttk.LabelFrame(tab,
                            text="矩阵表达式  支持: + - *  inv() T() det() rank()  ( )",
                            padding=5)
        ef.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ef.columnconfigure(0, weight=1)
        self.calc_entry = ttk.Entry(ef, font=('Consolas', 13))
        self.calc_entry.grid(row=0, column=0, sticky="ew", padx=(0, 5))
        self.calc_entry.bind('<Return>', lambda e: self._on_calc_eval())
        ttk.Button(ef, text="\uff1d", width=4,
                   command=self._on_calc_eval).grid(row=0, column=1)
        ttk.Button(ef, text="清空", width=5,
                   command=self._on_calc_clear).grid(
            row=0, column=2, padx=(2, 0))

        # 矩阵按钮
        mf = ttk.LabelFrame(
            tab, text="矩阵 (点击插入, 悬浮预览内容)", padding=5)
        mf.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self.calc_mat_btns = {}
        for i, name in enumerate(self.store.NAMES):
            btn = ttk.Button(mf, text=name, width=8,
                             command=lambda n=name: self._on_calc_insert(n))
            btn.grid(row=i // 5, column=i % 5, padx=2, pady=2)
            self.calc_mat_btns[name] = btn
        for c in range(5):
            mf.columnconfigure(c, weight=1)

        # 函数按钮
        ff = ttk.LabelFrame(tab, text="函数 (点击插入)", padding=5)
        ff.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        for text, func in [('inv()', 'inv'), ('T()', 'T'),
                           ('det()', 'det'), ('rank()', 'rank')]:
            ttk.Button(ff, text=text, width=8,
                       command=lambda f=func: self._on_calc_insert_func(f)
                       ).pack(side=tk.LEFT, padx=3)

        # 存储
        sf = ttk.Frame(tab)
        sf.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(sf, text="结果存储为:").pack(side=tk.LEFT)
        self.calc_store_target = ttk.Combobox(
            sf, values=self.store.NAMES, state='readonly', width=4)
        self.calc_store_target.pack(side=tk.LEFT, padx=5)
        ttk.Button(sf, text="存储", width=6,
                   command=self._on_calc_store).pack(side=tk.LEFT)

        # 结果
        rf = ttk.LabelFrame(tab, text="结果", padding=5)
        rf.grid(row=4, column=0, sticky="nsew")
        rf.columnconfigure(0, weight=1)
        rf.rowconfigure(0, weight=1)
        self.calc_result_text = ScrolledText(
            rf, height=10, width=80, state='disabled')
        self.calc_result_text.grid(row=0, column=0, sticky="nsew")
        tab.rowconfigure(4, weight=1)

        self._refresh_calc_buttons()

    def _refresh_calc_buttons(self):
        for name, defined, dims, _ in self.store.info:
            btn = self.calc_mat_btns[name]
            btn.configure(text=f"{name}:{dims}" if defined else f"{name}:-")
            if defined and not hasattr(btn, '_tip'):
                btn._tip = ToolTip(
                    btn, lambda n=name: self._format_matrix_tip(n))

    def _format_matrix_tip(self, name):
        mat = self.store.get(name)
        if mat is None:
            return None
        r, c = mat.shape
        disp = mat[:min(r, 8), :min(c, 8)]
        lines = [f"{name} ({r}\u00d7{c})"]
        lines.append(np.array2string(disp, precision=4, suppress_small=True,
                                     separator='  ', max_line_width=80))
        if r > 8 or c > 8:
            lines.append(
                f"... (仅显示前{min(r, 8)}行\u00d7{min(c, 8)}列)")
        return '\n'.join(lines)

    def _on_calc_insert(self, name):
        self.calc_entry.insert(tk.INSERT, name)
        self.calc_entry.focus_set()

    def _on_calc_insert_func(self, func):
        self.calc_entry.insert(tk.INSERT, f"{func}()")
        pos = self.calc_entry.index(tk.INSERT) - 1
        self.calc_entry.icursor(pos)
        self.calc_entry.focus_set()

    def _on_calc_eval(self):
        expr = self.calc_entry.get().strip()
        if not expr:
            return
        try:
            result = evaluate_expr(expr, self.store._data)
            self.calc_result = result
            self._show(self.calc_result_text, fmt(result))
            self.status.set(
                f"{expr}  =  ({result.shape[0]}\u00d7{result.shape[1]})")
        except Exception as e:
            messagebox.showerror("表达式错误", str(e))

    def _on_calc_store(self):
        target = self.calc_store_target.get()
        if not target:
            messagebox.showinfo("提示", "请选择存储目标槽位")
            return
        if self.calc_result is None:
            messagebox.showinfo("提示", "没有可存储的结果")
            return
        try:
            self.store.set(target, self.calc_result)
            self._cache_save(target, self.calc_result)
            self._refresh_all()
            self.status.set(f"结果已存储到矩阵 {target}")
        except MemoryError as e:
            messagebox.showerror("内存不足", str(e))

    def _on_calc_clear(self):
        self.calc_entry.delete(0, tk.END)
        self.calc_result = None
        self._show(self.calc_result_text, "")
        self.status.set("就绪")

    # ============================================================
    # 调整共用
    # ============================================================

    def _adj_row(self, parent, row, label, height=4):
        ctrl = ttk.Frame(parent)
        ctrl.grid(row=row, column=0, sticky="ew", pady=(8, 2))
        ttk.Label(ctrl, text=label).pack(side=tk.LEFT)

        ttk.Label(ctrl, text=" 从库:").pack(side=tk.LEFT, padx=(15, 0))
        var = tk.StringVar(value="手动")
        cb = ttk.Combobox(ctrl, textvariable=var,
                          values=["手动"] + self.store.NAMES,
                          state='readonly', width=4)
        cb.pack(side=tk.LEFT, padx=2)

        txt = tk.Text(parent, height=height, width=80)
        cb.bind('<<ComboboxSelected>>',
                lambda e, v=var, w=txt: self._adj_fill(v, w))

        ttk.Button(ctrl, text="导入txt", width=7,
                   command=lambda w=txt: self._import_txt(w)
                   ).pack(side=tk.LEFT, padx=(10, 2))
        ttk.Label(ctrl, text="行:").pack(side=tk.LEFT)
        rs = ttk.Spinbox(ctrl, from_=1, to=50, width=4)
        rs.pack(side=tk.LEFT, padx=2); rs.set(3)
        ttk.Label(ctrl, text="列:").pack(side=tk.LEFT, padx=(5, 0))
        cs = ttk.Spinbox(ctrl, from_=1, to=50, width=4)
        cs.pack(side=tk.LEFT, padx=2); cs.set(3)
        ttk.Button(ctrl, text="生成", width=5,
                   command=lambda w=txt, r=rs, c=cs:
                   self._gen_template(w, r, c)
                   ).pack(side=tk.LEFT, padx=(5, 0))

        txt.grid(row=row + 1, column=0, sticky="ew", pady=(0, 5))
        return txt, var

    def _adj_fill(self, var, widget):
        name = var.get()
        if name == "手动":
            return
        mat = self.store.get(name)
        if mat is not None:
            widget.delete('1.0', tk.END)
            widget.insert('1.0', mat_to_text(mat))

    # ============================================================
    # Tab 3: 间接平差
    # ============================================================

    def _tab_indirect(self):
        tab = ttk.Frame(self.nb, padding=10)
        self.nb.add(tab, text="间接平差")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(3, weight=1)

        ttk.Label(tab,
                  text="误差方程: V = AX \u2212 L      法方程: A\u1d40PA\u00b7X\u0302 = A\u1d40PL",
                  font=('Consolas', 10, 'bold'),
                  foreground='#1565C0').grid(
            row=0, column=0, sticky="w", pady=(0, 5))

        inf = ttk.Frame(tab)
        inf.grid(row=1, column=0, sticky="ew")
        inf.columnconfigure(0, weight=1)

        row = 0
        self.iA_txt, self.iA_var = self._adj_row(
            inf, row, "A 矩阵 (设计矩阵):", 5)
        row += 2
        self.iL_txt, self.iL_var = self._adj_row(
            inf, row, "L 向量 (观测值):", 3)
        row += 2

        pf = ttk.Frame(inf)
        pf.grid(row=row, column=0, sticky="ew", pady=(8, 2))
        ttk.Label(pf, text="P 矩阵 (权矩阵, 可选):").pack(side=tk.LEFT)
        self.iPdiag = tk.BooleanVar(value=False)
        ttk.Checkbutton(pf, text="对角输入",
                        variable=self.iPdiag).pack(side=tk.LEFT, padx=10)
        ttk.Label(pf, text="从库:").pack(side=tk.LEFT, padx=(15, 0))
        self.iP_var = tk.StringVar(value="手动")
        cb = ttk.Combobox(pf, textvariable=self.iP_var,
                          values=["手动"] + self.store.NAMES,
                          state='readonly', width=4)
        cb.pack(side=tk.LEFT, padx=2)
        self.iP_txt = tk.Text(inf, height=2, width=80)
        cb.bind('<<ComboboxSelected>>',
                lambda e, v=self.iP_var, w=self.iP_txt: self._adj_fill(v, w))
        ttk.Button(pf, text="导入txt", width=7,
                   command=lambda w=self.iP_txt: self._import_txt(w)
                   ).pack(side=tk.LEFT, padx=(10, 2))
        self.iP_txt.grid(row=row + 1, column=0, sticky="ew", pady=(0, 5))
        row += 2

        bf = ttk.Frame(inf)
        bf.grid(row=row, column=0, sticky="w", pady=(5, 0))
        ttk.Button(bf, text="计算", width=10,
                   command=self._calc_indirect).pack(
            side=tk.LEFT, padx=(0, 5))
        ttk.Button(bf, text="清空", width=10,
                   command=self._clear_indirect).pack(side=tk.LEFT)

        ttk.Label(tab, text="计算结果:").grid(
            row=2, column=0, sticky="w", pady=(10, 2))
        self.iRes = ScrolledText(
            tab, height=14, width=80, state='disabled')
        self.iRes.grid(row=3, column=0, sticky="nsew")

    def _clear_indirect(self):
        for w in (self.iA_txt, self.iL_txt, self.iP_txt):
            w.delete('1.0', tk.END)
        self.iA_var.set("手动"); self.iL_var.set("手动")
        self.iP_var.set("手动")
        self._show(self.iRes, ""); self.status.set("就绪")

    def _calc_indirect(self):
        try:
            A = self._mat(self.iA_txt, "A 矩阵")
            L = self._mat(self.iL_txt, "L 向量")
            if A is None or L is None:
                return
            if L.ndim == 1:
                L = L.reshape(-1, 1)

            pt = self.iP_txt.get('1.0', tk.END).strip()
            if pt:
                P = (np.diag([float(x) for x in pt.split()])
                     if self.iPdiag.get() else parse_matrix(pt))
                if P is None:
                    raise ValueError("P 矩阵格式错误")
            else:
                P = np.eye(L.shape[0])

            n, t = L.shape[0], A.shape[1]; r = n - t
            N = A.T @ P @ A; U = A.T @ P @ L
            X = la.solve(N, U); V = A @ X - L
            VTPV = (V.T @ P @ V).item()
            s0 = np.sqrt(VTPV / r) if r > 0 else float('nan')
            Qxx = la.inv(N); pstd = s0 * np.sqrt(np.diag(Qxx))

            lines = [
                f"{'=' * 55}\n  间接平差计算结果\n{'=' * 55}",
                f"n={n}  t={t}  r={r}",
                f"\n--- 参数 X ---\n{fmt(X)}",
                f"\n--- 残差 V ---\n{fmt(V)}",
                f"\n--- 观测值平差值 L\u0302 = L+V ---\n{fmt(L + V)}",
                f"\nV\u1d40PV = {VTPV:.6f}",
                f"\u03c3\u2080 = {s0:.6f}",
                f"\n--- Qxx ---\n{fmt(Qxx)}",
                "\n--- 参数中误差 ---"]
            for i, s in enumerate(pstd.flat):
                lines.append(f"  \u03c3_X{i + 1} = {s:.6f}")
            if t >= 2:
                Q2 = Qxx[:2, :2]
                lam = la.eigvals(Q2)
                if np.all(np.isreal(lam)):
                    lam = np.sort(np.real(lam))[::-1]
                    phi = np.degrees(np.arctan2(
                        2 * Q2[0, 1], Q2[0, 0] - Q2[1, 1])) / 2
                    E = s0 * np.sqrt(lam[0]); F = s0 * np.sqrt(lam[1])
                    lines.append(f"\n--- 误差椭圆 (X1-X2) ---")
                    lines.append(
                        f"  \u03c6 = {phi:.1f}\u00b0  E = {E:.6f}  F = {F:.6f}")

            summary = '\n'.join(lines)
            self._show(self.iRes, summary)
            self._save_results('间接平差', {
                '01_A_设计矩阵.txt': A,
                '02_L_观测值.txt': L,
                '03_P_权矩阵.txt': P,
                '04_N_ATPA.txt': N,
                '05_U_ATPL.txt': U,
                '06_X_参数平差值.txt': X,
                '07_V_残差.txt': V,
                '08_L_hat_观测平差值.txt': L + V,
                '09_Qxx_参数协因数阵.txt': Qxx,
                '10_sigma0.txt': f"{s0:.8g}\n",
                '11_param_std.txt':
                    '\n'.join(f"\u03c3_X{i + 1} = {s:.8g}"
                              for i, s in enumerate(pstd.flat)),
            }, summary)
            self.status.set("间接平差计算完成")
        except (np.linalg.LinAlgError, ValueError) as e:
            messagebox.showerror("错误", str(e))
            self.status.set("计算失败")

    # ============================================================
    # Tab 4: 条件平差
    # ============================================================

    def _tab_conditional(self):
        tab = ttk.Frame(self.nb, padding=10)
        self.nb.add(tab, text="条件平差")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(3, weight=1)

        ttk.Label(tab,
                  text="条件方程: AV + W = 0      法方程: AQA\u1d40\u00b7K + W = 0",
                  font=('Consolas', 10, 'bold'),
                  foreground='#1565C0').grid(
            row=0, column=0, sticky="w", pady=(0, 5))

        inf = ttk.Frame(tab)
        inf.grid(row=1, column=0, sticky="ew")
        inf.columnconfigure(0, weight=1)

        row = 0
        self.cA_txt, self.cA_var = self._adj_row(
            inf, row, "A 矩阵 (条件系数):", 5)
        row += 2
        self.cW_txt, self.cW_var = self._adj_row(
            inf, row, "W 向量 (闭合差):", 3)
        row += 2

        pf = ttk.Frame(inf)
        pf.grid(row=row, column=0, sticky="ew", pady=(8, 2))
        ttk.Label(pf, text="P 矩阵 (权矩阵, 可选):").pack(side=tk.LEFT)
        self.cPdiag = tk.BooleanVar(value=False)
        ttk.Checkbutton(pf, text="对角输入",
                        variable=self.cPdiag).pack(side=tk.LEFT, padx=10)
        ttk.Label(pf, text="从库:").pack(side=tk.LEFT, padx=(15, 0))
        self.cP_var = tk.StringVar(value="手动")
        cb = ttk.Combobox(pf, textvariable=self.cP_var,
                          values=["手动"] + self.store.NAMES,
                          state='readonly', width=4)
        cb.pack(side=tk.LEFT, padx=2)
        self.cP_txt = tk.Text(inf, height=2, width=80)
        cb.bind('<<ComboboxSelected>>',
                lambda e, v=self.cP_var, w=self.cP_txt: self._adj_fill(v, w))
        ttk.Button(pf, text="导入txt", width=7,
                   command=lambda w=self.cP_txt: self._import_txt(w)
                   ).pack(side=tk.LEFT, padx=(10, 2))
        self.cP_txt.grid(row=row + 1, column=0, sticky="ew", pady=(0, 5))
        row += 2

        bf = ttk.Frame(inf)
        bf.grid(row=row, column=0, sticky="w", pady=(5, 0))
        ttk.Button(bf, text="计算", width=10,
                   command=self._calc_conditional).pack(
            side=tk.LEFT, padx=(0, 5))
        ttk.Button(bf, text="清空", width=10,
                   command=self._clear_conditional).pack(side=tk.LEFT)

        ttk.Label(tab, text="计算结果:").grid(
            row=2, column=0, sticky="w", pady=(10, 2))
        self.cRes = ScrolledText(
            tab, height=14, width=80, state='disabled')
        self.cRes.grid(row=3, column=0, sticky="nsew")

    def _clear_conditional(self):
        for w in (self.cA_txt, self.cW_txt, self.cP_txt):
            w.delete('1.0', tk.END)
        self.cA_var.set("手动"); self.cW_var.set("手动")
        self.cP_var.set("手动")
        self._show(self.cRes, ""); self.status.set("就绪")

    def _calc_conditional(self):
        try:
            A = self._mat(self.cA_txt, "A 矩阵")
            W = self._mat(self.cW_txt, "W 向量")
            if A is None or W is None:
                return
            if W.ndim == 1:
                W = W.reshape(-1, 1)

            n = A.shape[1]; r = A.shape[0]
            pt = self.cP_txt.get('1.0', tk.END).strip()
            if pt:
                P = (np.diag([float(x) for x in pt.split()])
                     if self.cPdiag.get() else parse_matrix(pt))
                if P is None:
                    raise ValueError("P 矩阵格式错误")
            else:
                P = np.eye(n)

            Q = la.inv(P); Naa = A @ Q @ A.T
            K = -la.solve(Naa, W)
            V = Q @ A.T @ K
            VTPV = (V.T @ P @ V).item()
            s0 = np.sqrt(VTPV / r) if r > 0 else float('nan')
            Qvv = Q @ A.T @ la.inv(Naa) @ A @ Q
            vstd = s0 * np.sqrt(np.diag(Qvv))

            lines = [
                f"{'=' * 55}\n  条件平差计算结果\n{'=' * 55}",
                f"条件 r={r}  观测 n={n}",
                f"\n--- 联系数 K ---\n{fmt(K)}",
                f"\n--- 改正数 V ---\n{fmt(V)}",
                f"\nV\u1d40PV = {VTPV:.6f}",
                f"\u03c3\u2080 = {s0:.6f}",
                "\n--- 改正数中误差 ---"]
            for i, s in enumerate(vstd.flat):
                lines.append(f"  \u03c3_V{i + 1} = {s:.6f}")

            summary = '\n'.join(lines)
            self._show(self.cRes, summary)
            self._save_results('条件平差', {
                '01_A_条件系数阵.txt': A,
                '02_W_闭合差.txt': W,
                '03_P_权矩阵.txt': P,
                '04_Q_协因数阵_Pinv.txt': Q,
                '05_Naa_AQAT.txt': Naa,
                '06_K_联系数.txt': K,
                '07_V_改正数.txt': V,
                '08_Qvv_改正数协因数阵.txt': Qvv,
                '09_sigma0.txt': f"{s0:.8g}\n",
                '10_v_std.txt':
                    '\n'.join(f"\u03c3_V{i + 1} = {s:.8g}"
                              for i, s in enumerate(vstd.flat)),
            }, summary)
            self.status.set("条件平差计算完成")
        except (np.linalg.LinAlgError, ValueError) as e:
            messagebox.showerror("错误", str(e))
            self.status.set("计算失败")

    # ============================================================
    # Tab 5: 附有参数的条件平差
    # ============================================================

    def _tab_cond_param(self):
        tab = ttk.Frame(self.nb, padding=10)
        self.nb.add(tab, text="附参数条件平差")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(3, weight=1)

        ttk.Label(tab,
                  text="条件方程: AV + B\u03b4X\u0302 + W = 0      法方程: [AQA\u1d40  B; B\u1d40  0]\u00b7[K; \u03b4X\u0302] = [\u2212W; 0]",
                  font=('Consolas', 10, 'bold'),
                  foreground='#1565C0').grid(
            row=0, column=0, sticky="w", pady=(0, 5))

        inf = ttk.Frame(tab)
        inf.grid(row=1, column=0, sticky="ew")
        inf.columnconfigure(0, weight=1)

        row = 0
        self.cpA_txt, self.cpA_var = self._adj_row(
            inf, row, "A 矩阵 (条件系数, r\u00d7n):", 4)
        row += 2
        self.cpB_txt, self.cpB_var = self._adj_row(
            inf, row, "B 矩阵 (参数系数, r\u00d7u):", 4)
        row += 2
        self.cpW_txt, self.cpW_var = self._adj_row(
            inf, row, "W 向量 (闭合差):", 3)
        row += 2

        pf = ttk.Frame(inf)
        pf.grid(row=row, column=0, sticky="ew", pady=(8, 2))
        ttk.Label(pf, text="P 矩阵 (权矩阵, 可选):").pack(side=tk.LEFT)
        self.cpPdiag = tk.BooleanVar(value=False)
        ttk.Checkbutton(pf, text="对角输入",
                        variable=self.cpPdiag).pack(side=tk.LEFT, padx=10)
        ttk.Label(pf, text="从库:").pack(side=tk.LEFT, padx=(15, 0))
        self.cpP_var = tk.StringVar(value="手动")
        cb = ttk.Combobox(pf, textvariable=self.cpP_var,
                          values=["手动"] + self.store.NAMES,
                          state='readonly', width=4)
        cb.pack(side=tk.LEFT, padx=2)
        self.cpP_txt = tk.Text(inf, height=2, width=80)
        cb.bind('<<ComboboxSelected>>',
                lambda e, v=self.cpP_var, w=self.cpP_txt: self._adj_fill(v, w))
        ttk.Button(pf, text="导入txt", width=7,
                   command=lambda w=self.cpP_txt: self._import_txt(w)
                   ).pack(side=tk.LEFT, padx=(10, 2))
        self.cpP_txt.grid(row=row + 1, column=0, sticky="ew", pady=(0, 5))
        row += 2

        bf = ttk.Frame(inf)
        bf.grid(row=row, column=0, sticky="w", pady=(5, 0))
        ttk.Button(bf, text="计算", width=10,
                   command=self._calc_cond_param).pack(
            side=tk.LEFT, padx=(0, 5))
        ttk.Button(bf, text="清空", width=10,
                   command=self._clear_cond_param).pack(side=tk.LEFT)

        ttk.Label(tab, text="计算结果:").grid(
            row=2, column=0, sticky="w", pady=(10, 2))
        self.cpRes = ScrolledText(
            tab, height=14, width=80, state='disabled')
        self.cpRes.grid(row=3, column=0, sticky="nsew")

    def _clear_cond_param(self):
        for w in (self.cpA_txt, self.cpB_txt, self.cpW_txt, self.cpP_txt):
            w.delete('1.0', tk.END)
        self.cpA_var.set("手动"); self.cpB_var.set("手动")
        self.cpW_var.set("手动"); self.cpP_var.set("手动")
        self._show(self.cpRes, ""); self.status.set("就绪")

    def _calc_cond_param(self):
        """附有参数的条件平差"""
        try:
            A = self._mat(self.cpA_txt, "A 矩阵")
            B = self._mat(self.cpB_txt, "B 矩阵")
            W = self._mat(self.cpW_txt, "W 向量")
            if A is None or B is None or W is None:
                return
            if W.ndim == 1:
                W = W.reshape(-1, 1)

            c = A.shape[0]; n = A.shape[1]; u = B.shape[1]
            fr = c - u  # 自由度 = 条件方程数 - 参数数

            pt = self.cpP_txt.get('1.0', tk.END).strip()
            if pt:
                P = (np.diag([float(x) for x in pt.split()])
                     if self.cpPdiag.get() else parse_matrix(pt))
                if P is None:
                    raise ValueError("P 矩阵格式错误")
            else:
                P = np.eye(n)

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

            M_inv = la.inv(M)
            # Qxx = (Bᵀ Naa⁻¹ B)⁻¹  (M⁻¹右下角是负值, 不能用)
            Qxx = la.inv(B.T @ la.solve(Naa, B))
            pstd = s0 * np.sqrt(np.diag(Qxx))

            lines = [
                f"{'=' * 55}\n  附有参数的条件平差\n{'=' * 55}",
                f"方程 c={c}  参数 u={u}  观测 n={n}  自由度 r={fr}",
                f"\n--- 联系数 K ---\n{fmt(K)}",
                f"\n--- 参数改正数 \u03b4X\u0302 ---\n{fmt(dX)}",
                f"\n--- 改正数 V ---\n{fmt(V)}",
                f"\nV\u1d40PV = {VTPV:.6f}",
                f"\u03c3\u2080 = {s0:.6f}",
                f"\n--- 参数协因数阵 Qxx ---\n{fmt(Qxx)}",
                "\n--- 参数中误差 ---"]
            for i, s in enumerate(pstd.flat):
                lines.append(f"  \u03c3_X{i + 1} = {s:.6f}")

            summary = '\n'.join(lines)
            self._show(self.cpRes, summary)
            self._save_results('附参数条件平差', {
                '01_A_条件系数阵.txt': A,
                '02_B_参数系数阵.txt': B,
                '03_W_闭合差.txt': W,
                '04_P_权矩阵.txt': P,
                '05_Q_协因数阵_Pinv.txt': Q,
                '06_Naa_AQAT.txt': Naa,
                '07_M_联立法方程系数阵.txt': M,
                '08_M_inv_联立法方程逆阵.txt': M_inv,
                '09_K_联系数.txt': K,
                '10_dX_参数改正数.txt': dX,
                '11_V_改正数.txt': V,
                '12_Qxx_参数协因数阵.txt': Qxx,
                '13_sigma0.txt': f"{s0:.8g}\n",
                '14_param_std.txt':
                    '\n'.join(f"\u03c3_X{i + 1} = {s:.8g}"
                              for i, s in enumerate(pstd.flat)),
            }, summary)
            self.status.set("附有参数的条件平差计算完成")
        except (np.linalg.LinAlgError, ValueError) as e:
            messagebox.showerror("错误", str(e))
            self.status.set("计算失败")

    # ============================================================
    # 通用方法
    # ============================================================

    def _save_results(self, subdir_prefix, files, summary):
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        result_dir = os.path.join(self.cache_dir, f"{subdir_prefix}_{ts}")
        os.makedirs(result_dir, exist_ok=True)
        for filename, data in files.items():
            path = os.path.join(result_dir, filename)
            if isinstance(data, np.ndarray):
                np.savetxt(path, data, fmt='%.8g',
                           header=filename.replace('.txt', ''))
            else:
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(str(data))
        with open(os.path.join(result_dir, 'summary.txt'), 'w',
                  encoding='utf-8') as f:
            f.write(summary)
        self.status.set(f"结果已保存到 {os.path.basename(result_dir)}/")

    def _mat(self, w, name):
        t = w.get('1.0', tk.END).strip()
        if not t:
            messagebox.showwarning("输入为空", f"请输入 {name}")
            return None
        try:
            m = parse_matrix(t)
            if m is None:
                messagebox.showwarning("格式错误", f"{name} 格式不正确")
            return m
        except ValueError as e:
            messagebox.showerror("格式错误", str(e))
            return None

    def _show(self, w, text):
        w.configure(state='normal')
        w.delete('1.0', tk.END)
        w.insert('1.0', text)
        w.configure(state='disabled')

    def _import_txt(self, widget):
        path = filedialog.askopenfilename(
            title="导入矩阵数据",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()
            widget.delete('1.0', tk.END)
            widget.insert('1.0', content)
            self.status.set(f"已导入: {os.path.basename(path)}")
        except Exception as e:
            messagebox.showerror("导入失败", str(e))

    def _gen_template(self, widget, r_sb, c_sb):
        try:
            rows = int(r_sb.get()); cols = int(c_sb.get())
        except ValueError:
            return
        if rows < 1 or cols < 1:
            return
        template = '\n'.join(
            [' '.join(['0'] * cols) for _ in range(rows)])
        widget.delete('1.0', tk.END)
        widget.insert('1.0', template)
        self.status.set(f"已生成 {rows}\u00d7{cols} 模板")

    def _refresh_all(self):
        self._refresh_manager()
        self._refresh_calc_buttons()

    def run(self):
        self.root.mainloop()
