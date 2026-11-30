"""產生 static/data/sprites.json（原創像素圖，程序化／手繪字串）。
用法：python tools/make_sprites.py [--preview out.png]
"""
import json
import math
import os
import sys

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "static", "data", "sprites.json")

BASE = {
    "K": "#231815", "W": "#ffffff", "S": "#fcc9a0", "s": "#e39a6c", "M": "#5a3a1e",
    "B": "#3a6fe0", "b": "#2447a8", "Y": "#f7c91d", "y": "#c99a0a", "N": "#8a5326",
    "n": "#55300f", "O": "#f08a24", "o": "#b9601a", "L": "#f7e07c", "E": "#8fa3b5",
    "e": "#5d6f84", "V": "#8f5bd6", "v": "#5a3597", "C": "#6fe0e8", "c": "#2fa4b0",
    "T": "#c84a3a", "D": "#9a9a9a", "d": "#6a6a6a", "A": "#ff5a3c",
}


def pal(**kw):
    p = dict(BASE)
    p.update(kw)
    return p


HERO = [
    "................",
    ".....KKKKKK.....",
    "....KRRRRRRK....",
    "...KRRRWWRRRK...",
    "..KRRRRWWRRRRK..",
    ".KrrrrrrrrrrrrK.",
    "..KSSSSSSSSSSK..",
    "..KSSKSSSSKSSK..",
    "..KSSSSssSSSSK..",
    "..KSMMMMMMMMSK..",
    "...KKKSSSSKKK...",
    "..KRRBBBBBBRRK..",
    ".KSKRBYBBYBRKSK.",
    "..KKBBBBBBBBKK..",
    "...KBBBKKBBBK...",
    "...KNNNK.KNNNK..",
]

PRINCESS = [
    "................",
    "....Y..YY..Y....",
    "....KYYYYYYK....",
    "...KLLLLLLLLK...",
    "..KLLLLLLLLLLK..",
    "..KLLSSSSSSLLK..",
    "..KLSSSSSSSSLK..",
    "..KLSKSSSSKSLK..",
    "..KLSSSSSSSSLK..",
    "..KLSSSppSSSLK..",
    "..KLLKSSSSKLLK..",
    "..KLPPPBBPPPLK..",
    "..KLPPPPPPPPLK..",
    "...KPPPPPPPPK...",
    "..KPPPpPPpPPPK..",
    ".KPPPPPPPPPPPPK.",
]

MINER = [
    "................",
    "......KKKK......",
    ".....KYYYYK.....",
    "....KYYWWYYK....",
    "...KYYYYYYYYK...",
    "..KyyyyyyyyyyK..",
    "..KSSSSSSSSSSK..",
    "..KSSKSSSSKSSK..",
    "..KSSSSSSSSSSK..",
    "..KSSSSssSSSSK..",
    "...KKSSSSSSKK...",
    "..KOOOOOOOOOOK..",
    ".KSKOOYOOYOOKSK.",
    "..KKNNNNNNNNKK..",
    "...KNNNKKNNNK...",
    "...KnnnK.KnnnK..",
]

ITEM_SLOW = [   # 慢走：靴子 + 小箭頭
    "................",
    "....KKKK........",
    "...KNNNNK.......",
    "...KNLLNK.......",
    "...KNNNNK.......",
    "...KNNNNK.......",
    "...KNNNNK.......",
    "...KNNNNKKKK....",
    "...KNNNNNNNNK...",
    "..KNNNNNNNNNNK..",
    "..KNNNNNNNNNNK..",
    "..KnnnnnnnnnnK..",
    "..KKKKKKKKKKKK..",
    "................",
    ".C.C.C..........",
    "................",
]

ITEM_REGRET = [  # 反悔：倒帶 ◀◀
    "................",
    "................",
    "......K.....K...",
    ".....KC....KC...",
    "....KCC...KCC...",
    "...KCCC..KCCC...",
    "..KCCCC.KCCCC...",
    ".KCCCCCKCCCCC...",
    ".KcCCCCKcCCCC...",
    "..KcCCC.KcCCC...",
    "...KcCC..KcCC...",
    "....KcC...KcC...",
    ".....Kc....Kc...",
    "......K.....K...",
    "................",
    "................",
]

ITEM_RISK = [    # 富貴險中求：紅色幸運骰
    "................",
    "..KKKKKKKKKKKK..",
    ".KAAAAAAAAAAAAK.",
    ".KAYYAAAAAAYYAK.",
    ".KAYYAAAAAAYYAK.",
    ".KAAAAAAAAAAAAK.",
    ".KAAAAAAAAAAAAK.",
    ".KAAAAYYYYAAAAK.",
    ".KAAAAYYYYAAAAK.",
    ".KAAAAAAAAAAAAK.",
    ".KAAAAAAAAAAAAK.",
    ".KAYYAAAAAAYYAK.",
    ".KAYYAAAAAAYYAK.",
    ".KAAAAAAAAAAAAK.",
    "..KKKKKKKKKKKK..",
    "................",
]

ITEM_WALL = [    # 嘆息之壁：磚牆（橘）
    "................",
    "................",
    "KKKKKKKKKKKKKKKK",
    "KOOOOKOOOOOKOOOK",
    "KOOOOKOOOOOKOOOK",
    "KKKKKKKKKKKKKKKK",
    "KOOKOOOOOKOOOOOK",
    "KOOKOOOOOKOOOOOK",
    "KKKKKKKKKKKKKKKK",
    "KOOOOKOOOOOKOOOK",
    "KOOOOKOOOOOKOOOK",
    "KKKKKKKKKKKKKKKK",
    "KOOKOOOOOKOOOOOK",
    "KoOKoOOOOKoOOOOK",
    "KKKKKKKKKKKKKKKK",
    "................",
]

ITEM_SWAP = [    # 奪捨：交換箭頭 ⇄
    "................",
    "................",
    "........K.......",
    "........KK......",
    "..KKKKKKKVK.....",
    "..KVVVVVVVVK....",
    "..KVVVVVVVVVK...",
    "..KVVVVVVVVK....",
    "..KKKKKKKVK.....",
    "........KK......",
    "......KK........",
    ".....KVK........",
    "....KVVVKKKKKK..",
    "...KVVVVVVVVVK..",
    "....KVVVVVVVVK..",
    ".....KVKKKKKK...",
]

QBLOCK = [
    "KKKKKKKKKKKKKKKK",
    "KYYYYYYYYYYYYyYK",
    "KYKYYYYYYYYYYKyK",
    "KYYYYKKKKKYYYYyK",
    "KYYYKKyyyKKYYYyK",
    "KYYYKKYYYKKYYYyK",
    "KYYYYYYYKKYYYYyK",
    "KYYYYYYKKYYYYYyK",
    "KYYYYYYKYYYYYYyK",
    "KYYYYYYYYYYYYYyK",
    "KYYYYYYKKYYYYYyK",
    "KYYYYYYKKYYYYYyK",
    "KYKYYYYYYYYYYKyK",
    "KYYYYYYYYYYYYyyK",
    "KyyyyyyyyyyyyyyK",
    "KKKKKKKKKKKKKKKK",
]

BARRIER = [  # 屏障：紫色魔法石牆（嘆息之壁放置的屏障）
    "................",
    "..VV........VV..",
    "..VKKKKKKKKKKV..",
    ".KEEEEKEEEEEKEK.",
    ".KEEEEKEEEEEKEK.",
    ".KKKKKKKKKKKKKK.",
    ".KEEKEEEEEKEEEK.",
    ".KEEKEEEEEKEEEK.",
    ".KKKKKKKKKKKKKK.",
    ".KEEEEKEEEEEKEK.",
    ".KEEEEKEEEEEKEK.",
    ".KKKKKKKKKKKKKK.",
    ".KEEKEEEEEKEEEK.",
    ".KeEKeEEEEKeEEK.",
    ".KKKKKKKKKKKKKK.",
    "..VV........VV..",
]

CASTLE = [
    "................",
    "..T.....TT.....T",
    "..TT....TT.....T",
    "..KKK..KKKK..KKK",
    ".KDDDKKKDDKKKDDK",
    ".KDKDKDKDDKDKDDK",
    ".KDDDDDDDDDDDDDK",
    ".KDDDKKKKKKDDDDK",
    ".KDDKKCCCCKKDDDK",
    ".KDDKCCCCCCKDDDK",
    ".KDDKCCCCCCKDDDK",
    ".KDDDKKKKKKDDDDK",
    ".KDDDKNNNNKDDDDK",
    ".KDDDKNNNNKDDDDK",
    ".KDDDKNNNNKDDDDK",
    "KKKKKKKKKKKKKKKK",
]

FLAG = [
    "................",
    "...KKKKKKKK.....",
    "...KRRRRRRRK....",
    "...KRRWWRRRRK...",
    "...KRRWWRRRK....",
    "...KRRRRRRK.....",
    "...KRRRRRK......",
    "...KKKKKK.......",
    "...KD...........",
    "...KD...........",
    "...KD...........",
    "...KD...........",
    "...KD...........",
    "..KKDKK.........",
    ".KDDDDDK........",
    "KKKKKKKKK.......",
]

PIPE = [  # 綠色管道（俯視口）
    "................",
    "..KKKKKKKKKKKK..",
    ".KGGGGGGGGGGGGK.",
    ".KGlGGGGGGGGGgK.",
    ".KGKKKKKKKKKKgK.",
    ".KGKddddddddKgK.",
    ".KGKddddddddKgK.",
    ".KGKddddddddKgK.",
    ".KGKKKKKKKKKKgK.",
    ".KGGGGGGGGGGGgK.",
    "..KKKKKKKKKKKK..",
    "...KGlGGGGGgK...",
    "...KGlGGGGGgK...",
    "...KGlGGGGGgK...",
    "...KGlGGGGGgK...",
    "...KKKKKKKKKK...",
]

VINE = [  # 藤蔓
    "................",
    "......KK........",
    ".....KGGK.......",
    "..KK..KGGK..KK..",
    ".KGGK..KGK.KGGK.",
    ".KGGGK.KGKKGGGK.",
    "..KGGGKKGKGGGK..",
    "...KKGGKGGKKK...",
    ".....KKGGK......",
    "......KGgK......",
    "....KKGgK.......",
    "...KGGKgK.......",
    "...KGGGKgKK.....",
    "....KKGKGGGK....",
    ".......KKGGK....",
    "........KKK.....",
]


def burst():
    """擊退：星爆（程序化）。"""
    rows = []
    cx = cy = 7.5
    for y in range(16):
        row = ""
        for x in range(16):
            dx, dy = x - cx, y - cy
            r = math.hypot(dx, dy)
            th = math.atan2(dy, dx)
            R = 5.2 + 2.6 * math.cos(8 * th)
            R2 = 3.4 + 1.3 * math.cos(8 * th)
            if r <= R2:
                row += "Y"
            elif r <= R - 0.9:
                row += "O"
            elif r <= R:
                row += "K"
            else:
                row += "."
        rows.append(row)
    # 中央拳頭點綴
    mid = ["..", ".."]
    return rows


def sprite(rows, palette):
    assert len(rows) == 16, (len(rows), rows)
    for r in rows:
        assert len(r) == 16, (len(r), r)
    used = {ch for r in rows for ch in r if ch != "."}
    missing = used - set(palette)
    assert not missing, missing
    return {"w": 16, "h": 16, "rows": rows, "palette": {k: palette[k] for k in used}}


def main():
    data = {"characters": {}, "items": {}, "tiles": {}}
    data["characters"]["red"] = sprite(HERO, pal(R="#e83a2c", r="#a8221a"))
    data["characters"]["green"] = sprite(HERO, pal(R="#2fb84a", r="#1c7a30", B="#3a56c4"))
    data["characters"]["pink"] = sprite(PRINCESS, pal(P="#f46fae", p="#c4407f"))
    data["characters"]["yellow"] = sprite(MINER, pal())
    data["items"]["slow_walk"] = sprite(ITEM_SLOW, pal())
    data["items"]["regret"] = sprite(ITEM_REGRET, pal())
    data["items"]["knockback"] = sprite(burst(), pal())
    data["items"]["rich_risk"] = sprite(ITEM_RISK, pal())
    data["items"]["sigh_wall"] = sprite(ITEM_WALL, pal())
    data["items"]["swap"] = sprite(ITEM_SWAP, pal())
    data["tiles"]["qblock"] = sprite(QBLOCK, pal())
    data["tiles"]["barrier"] = sprite(BARRIER, pal())
    data["tiles"]["castle"] = sprite(CASTLE, pal())
    data["tiles"]["flag"] = sprite(FLAG, pal(R="#e83a2c"))
    data["tiles"]["pipe"] = sprite(PIPE, pal(G="#2fc04a", g="#1c8a32", l="#8cf29a", d="#0d2b12"))
    data["tiles"]["vine"] = sprite(VINE, pal(G="#38c85a", g="#1f8a3a"))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print("wrote", OUT)
    if "--preview" in sys.argv:
        from PIL import Image
        path = sys.argv[sys.argv.index("--preview") + 1]
        groups = [list(data["characters"].values()), list(data["items"].values()), list(data["tiles"].values())]
        scale = 8
        W = max(len(g) for g in groups) * 17 * scale
        H = len(groups) * 17 * scale
        img = Image.new("RGB", (W, H), (60, 70, 110))
        for gi, g in enumerate(groups):
            for si, sp in enumerate(g):
                for y, row in enumerate(sp["rows"]):
                    for x, ch in enumerate(row):
                        if ch == ".":
                            continue
                        c = sp["palette"][ch].lstrip("#")
                        rgb = tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
                        for dy in range(scale):
                            for dx in range(scale):
                                img.putpixel(((si * 17 + x) * scale + dx, (gi * 17 + y) * scale + dy), rgb)
        img.save(path)
        print("preview", path)


if __name__ == "__main__":
    main()
