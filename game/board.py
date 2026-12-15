"""棋盤座標：忠實移植原始 M.py 的 get_position / get_cell_number。

棋盤為 7 列 x 10 欄；第 0/2/4/6 列為格子列，第 1/3/5 列為連接層與層的台階。
第 1 層在最下方（row 6），向右；第 2 層向左；第 3 層向右；第 4 層在最上方（row 0），向左。
"""
from .constants import BOARD_SIZE, PIPES, VINES

GRID_ROWS = 7
GRID_COLS = 10
CELL_ROWS = (0, 2, 4, 6)


def get_position(cell_number):
    """格子編號 -> (row, col)。"""
    if not 1 <= cell_number <= BOARD_SIZE:
        return None
    layer = (cell_number - 1) // 10
    n = (cell_number - 1) % 10
    row = 6 - layer * 2
    col = n if layer % 2 == 0 else 9 - n
    return row, col


def get_cell_number(row, col):
    """(row, col) -> 格子編號；非格子列回傳 None。"""
    if row not in CELL_ROWS:
        return None
    if not 0 <= col <= 9:
        return None
    layer = (6 - row) // 2
    n = col if layer % 2 == 0 else 9 - col
    return layer * 10 + n + 1


def get_layer(cell_number):
    return (cell_number - 1) // 10 + 1


def transport_cells():
    """所有傳送點（管道 / 藤蔓的入口與出口）。"""
    cells = set()
    for a, b in list(PIPES.items()) + list(VINES.items()):
        cells.add(a)
        cells.add(b)
    return cells


def ladder_slots():
    """連接層與層的梯子位置（對應原始地圖的 🔺）。梯子不算格數，只標示往上走的方向。
    回傳 (row, col, 起點格, 終點格)。"""
    return [(5, 9, 10, 11), (3, 0, 20, 21), (1, 9, 30, 31)]


def build_layout():
    """給前端（2D 與日後 3D）使用的版面資料。邏輯座標一律由此產生。"""
    cells = []
    for n in range(1, BOARD_SIZE + 1):
        row, col = get_position(n)
        kind = "normal"
        link = None
        if n == 1:
            kind = "start"
        elif n == BOARD_SIZE:
            kind = "goal"
        if n in PIPES:
            kind, link = "pipe_in", PIPES[n]
        elif n in PIPES.values():
            kind = "pipe_out"
            link = [a for a, b in PIPES.items() if b == n][0]
        elif n in VINES:
            kind, link = "vine_in", VINES[n]
        elif n in VINES.values():
            kind = "vine_out"
            link = [a for a, b in VINES.items() if b == n][0]
        cells.append({
            "number": n, "row": row, "col": col,
            "layer": get_layer(n), "kind": kind, "link": link,
        })
    return {
        "rows": GRID_ROWS, "cols": GRID_COLS,
        "cells": cells,
        "ladders": [{"row": r, "col": c, "from": a, "to": b} for r, c, a, b in ladder_slots()],
        "pipes": [{"from": a, "to": b} for a, b in PIPES.items()],
        "vines": [{"from": a, "to": b} for a, b in VINES.items()],
    }


def cell_below(cell_number):
    """正下方一層同一欄的格子；最下層回傳原格。"""
    row, col = get_position(cell_number)
    if row >= 6:
        return cell_number
    return get_cell_number(row + 2, col)


def layer_cells(layer):
    return list(range((layer - 1) * 10 + 1, layer * 10 + 1))
