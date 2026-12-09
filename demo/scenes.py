"""자체 제작 방 일러스트(SVG). 외부 이미지·실제 게임 화면·캐릭터를 쓰지 않는다.

방마다 벽·바닥 색, 창밖 풍경, 대표 소품을 다르게 그린다. 소품 그림은 방 데이터의 소품 태그
(꽃·나무·책·찻잔)에 대응하는 단순 도형이며, 공식 아이템의 모양을 본뜬 것이 아니다.
대표 방 2곳(햇살 꽃방·달빛 책방)은 장식을 더 넣었고, 나머지(확장 방 07~18 포함)는 같은 스타일의 공통 구성이다.
화분과 방문 캐릭터는 stage/index.html이 이 그림 위에 따로 올린다.
"""
from __future__ import annotations

import base64
from functools import lru_cache

W, H, FLOOR_Y = 400, 250, 168


def _g(x: float, y: float, s: float, body: str) -> str:
    return f'<g transform="translate({x},{y}) scale({s})">{body}</g>'


# ------------------------------------------------------------------ 소품 (원점 = 바닥에 닿는 중앙)
def flower_pot(x, y, s=1.0, petal="#F0627E", pot="#D98A5B"):
    stems = "".join(f'<path d="M0,-14 Q{dx / 2},-30 {dx},{dy}" stroke="#5FA35A" stroke-width="2.5" fill="none"/>'
                    for dx, dy in ((-11, -38), (0, -46), (11, -38)))
    heads = "".join(
        f'<g transform="translate({dx},{dy})">'
        + "".join(f'<circle cx="{px}" cy="{py}" r="4.6" fill="{petal}"/>' for px, py in ((0, -5), (5, 0), (0, 5), (-5, 0)))
        + '<circle r="3" fill="#FFD75E"/></g>' for dx, dy in ((-11, -38), (0, -46), (11, -38)))
    leaves = '<ellipse cx="-7" cy="-22" rx="6" ry="3" fill="#6DB868" transform="rotate(-30 -7 -22)"/>' \
             '<ellipse cx="7" cy="-24" rx="6" ry="3" fill="#6DB868" transform="rotate(30 7 -24)"/>'
    body = f'<path d="M-12,-16 L12,-16 L9,0 L-9,0 Z" fill="{pot}"/><rect x="-14" y="-19" width="28" height="5" rx="2" fill="{pot}"/>'
    return _g(x, y, s, stems + leaves + heads + body)


def tulips(x, y, s=1.0):
    out = ""
    for dx, c in ((-12, "#F27A9B"), (0, "#F6B03C"), (12, "#E9546B")):
        out += (f'<path d="M{dx},0 L{dx},-26" stroke="#5FA35A" stroke-width="2.5"/>'
                f'<path d="M{dx - 6},-26 Q{dx - 6},-40 {dx},-34 Q{dx + 6},-40 {dx + 6},-26 Q{dx},-20 {dx - 6},-26 Z" fill="{c}"/>'
                f'<path d="M{dx},-6 Q{dx + 8},-12 {dx + 7},-20" stroke="#6DB868" stroke-width="3" fill="none"/>')
    return _g(x, y, s, out)


def hydrangea(x, y, s=1.0):
    dots = "".join(f'<circle cx="{cx}" cy="{cy}" r="6" fill="{c}"/>' for cx, cy, c in (
        (-9, -34, "#8FA8F0"), (0, -40, "#B79BEA"), (9, -34, "#7FB6EE"), (-4, -29, "#B79BEA"), (5, -28, "#8FA8F0")))
    return _g(x, y, s, '<path d="M-7,-20 L7,-20 L5,0 L-5,0 Z" fill="#F4F0FA" stroke="#C9BDE6" stroke-width="1.5"/>'
              '<ellipse cx="-10" cy="-24" rx="7" ry="3.5" fill="#6DB868"/><ellipse cx="10" cy="-24" rx="7" ry="3.5" fill="#6DB868"/>' + dots)


def rug(x, y, s=1.0, fill="#FBD3DD", edge="#F29DB4", motif="#F0627E"):
    motifs = "".join(f'<circle cx="{cx}" cy="0" r="4" fill="{motif}"/><circle cx="{cx}" cy="0" r="1.6" fill="#FFE27A"/>'
                     for cx in (-36, -12, 12, 36))
    return _g(x, y, s, f'<ellipse rx="62" ry="15" fill="{fill}" stroke="{edge}" stroke-width="3"/>' + motifs)


def chair(x, y, s=1.0, wood="#B8743F"):
    return _g(x, y, s, f'<rect x="-13" y="-52" width="5" height="52" rx="2" fill="{wood}"/>'
              f'<rect x="8" y="-52" width="5" height="52" rx="2" fill="{wood}"/>'
              f'<rect x="-13" y="-50" width="26" height="6" rx="2" fill="{wood}"/>'
              f'<rect x="-13" y="-38" width="26" height="5" rx="2" fill="{wood}"/>'
              f'<rect x="-17" y="-26" width="34" height="7" rx="3" fill="#D99A5E"/>'
              f'<rect x="-16" y="-20" width="5" height="20" fill="{wood}"/><rect x="11" y="-20" width="5" height="20" fill="{wood}"/>')


def tree(x, y, s=1.0):
    return _g(x, y, s, '<path d="M-10,-14 L10,-14 L8,0 L-8,0 Z" fill="#C98552"/>'
              '<rect x="-3" y="-44" width="6" height="32" fill="#8A5A34"/>'
              '<circle cx="0" cy="-56" r="19" fill="#63B26A"/><circle cx="-14" cy="-46" r="12" fill="#77C47C"/>'
              '<circle cx="14" cy="-46" r="12" fill="#57A862"/>'
              '<circle cx="-6" cy="-58" r="3" fill="#E9546B"/><circle cx="9" cy="-50" r="3" fill="#E9546B"/>')


def bookshelf(x, y, s=1.0, wood="#7A5236", door=False):
    colors = ["#E9546B", "#F6B03C", "#5C9BD6", "#7BC47F", "#B79BEA", "#F28C5B", "#58B5B0"]
    books = ""
    for row in range(3):
        bx = -30
        for i in range(7):
            w = 6 + (i * 3 + row) % 4
            h = 20 + (i * 5 + row * 3) % 8
            if bx + w > 30:
                break
            books += f'<rect x="{bx}" y="{-96 + row * 31 + (28 - h)}" width="{w}" height="{h}" rx="1" fill="{colors[(i + row * 2) % 7]}"/>'
            bx += w + 1.5
    shelves = "".join(f'<rect x="-33" y="{-68 + r * 31}" width="66" height="4" fill="{wood}"/>' for r in range(3))
    frame = (f'<rect x="-36" y="-102" width="72" height="102" rx="4" fill="{wood}"/>'
             f'<rect x="-32" y="-98" width="64" height="94" rx="2" fill="#3B2A22"/>')
    extra = '<circle cx="26" cy="-48" r="3.5" fill="#F6D26B"/><path d="M-36,-102 Q0,-122 36,-102 Z" fill="#7A5236"/>' if door else ""
    return _g(x, y, s, frame + books + shelves + extra)


def open_book(x, y, s=1.0, mark=None):
    m = f'<rect x="-2" y="-12" width="4" height="14" fill="{mark}"/>' if mark else ""
    return _g(x, y, s, '<path d="M0,-4 Q-12,-12 -24,-6 L-24,6 Q-12,0 0,8 Z" fill="#FFF8E8" stroke="#C9A77A" stroke-width="1.5"/>'
              '<path d="M0,-4 Q12,-12 24,-6 L24,6 Q12,0 0,8 Z" fill="#FFFDF5" stroke="#C9A77A" stroke-width="1.5"/>'
              '<path d="M-19,-3 Q-11,-7 -4,-2 M-19,1 Q-11,-3 -4,2 M4,-2 Q11,-7 19,-3 M4,2 Q11,-3 19,1" stroke="#B9A891" stroke-width="1" fill="none"/>' + m)


def candle(x, y, s=1.0):
    return _g(x, y, s, '<circle cx="0" cy="-30" r="30" fill="url(#glow)"/>'
              '<rect x="-5" y="-22" width="10" height="22" rx="2" fill="#FFF3D6"/>'
              '<path d="M0,-36 Q6,-28 0,-22 Q-6,-28 0,-36 Z" fill="#FFB84D"/><ellipse cx="0" cy="0" rx="9" ry="3" fill="#C9A77A"/>')


def table(x, y, s=1.0, top="#E9C9A0", leg="#B8895C", w=46):
    return _g(x, y, s, f'<rect x="-5" y="-26" width="10" height="26" fill="{leg}"/>'
              f'<ellipse cx="0" cy="0" rx="18" ry="4" fill="{leg}"/>'
              f'<ellipse cx="0" cy="-28" rx="{w}" ry="9" fill="{top}"/><ellipse cx="0" cy="-30" rx="{w}" ry="9" fill="{top}" stroke="{leg}" stroke-width="1.5"/>')


def teacup(x, y, s=1.0, cup="#FFFFFF", band="#8CC6B0"):
    return _g(x, y, s, '<ellipse cx="0" cy="0" rx="13" ry="3.5" fill="#F3ECE2" stroke="#D8CBB8" stroke-width="1"/>'
              f'<path d="M-9,-13 L9,-13 Q9,-1 0,-1 Q-9,-1 -9,-13 Z" fill="{cup}" stroke="#D8CBB8" stroke-width="1"/>'
              f'<rect x="-9" y="-11" width="18" height="3" fill="{band}"/>'
              '<path d="M9,-11 Q16,-10 10,-4" stroke="#D8CBB8" stroke-width="2" fill="none"/>'
              '<path d="M-3,-17 Q-6,-22 -2,-26 M3,-17 Q0,-22 4,-27" stroke="#FFFFFF" stroke-opacity=".8" stroke-width="1.6" fill="none"/>')


def teapot(x, y, s=1.0, body="#F7C9D4", trim="#E58FA6"):
    return _g(x, y, s, f'<ellipse cx="0" cy="-11" rx="15" ry="12" fill="{body}" stroke="{trim}" stroke-width="1.5"/>'
              f'<path d="M14,-14 Q24,-18 25,-24" stroke="{trim}" stroke-width="4" fill="none" stroke-linecap="round"/>'
              f'<path d="M-14,-16 Q-25,-12 -14,-5" stroke="{trim}" stroke-width="3" fill="none"/>'
              f'<ellipse cx="0" cy="-22" rx="8" ry="2.5" fill="{trim}"/><circle cx="0" cy="-26" r="2.6" fill="{trim}"/>')


def cushion(x, y, s=1.0, fill="#C9D8B6"):
    return _g(x, y, s, f'<ellipse rx="22" ry="7" fill="{fill}" stroke="#A9BD92" stroke-width="1.5"/>')


def bed(x, y, s=1.0):
    return _g(x, y, s, '<rect x="-60" y="-26" width="120" height="26" rx="6" fill="#F7B7C6"/>'
              '<rect x="-62" y="-52" width="12" height="52" rx="4" fill="#C98552"/>'
              '<rect x="-48" y="-36" width="34" height="14" rx="6" fill="#FFFFFF"/>'
              '<rect x="-60" y="-22" width="120" height="8" fill="#FBD3DD"/>')


def watering_can(x, y, s=1.0):
    return _g(x, y, s, '<rect x="-11" y="-20" width="22" height="20" rx="4" fill="#7FB6EE"/>'
              '<path d="M11,-12 L26,-22" stroke="#7FB6EE" stroke-width="5" stroke-linecap="round"/>'
              '<path d="M-11,-16 Q-22,-10 -11,-4" stroke="#5C9BD6" stroke-width="3" fill="none"/>'
              '<circle cx="28" cy="-23" r="4" fill="#5C9BD6"/>')


# ------------------------------------------------------------------ 방 구성
def _window(x, y, w, h, sky, frame, inner):
    return (f'<rect x="{x - 5}" y="{y - 5}" width="{w + 10}" height="{h + 10}" rx="8" fill="{frame}"/>'
            f'<clipPath id="win"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4"/></clipPath>'
            f'<g clip-path="url(#win)"><rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{sky}"/>{inner}</g>'
            f'<path d="M{x + w / 2},{y} V{y + h} M{x},{y + h / 2} H{x + w}" stroke="{frame}" stroke-width="4"/>'
            f'<rect x="{x - 9}" y="{y + h + 3}" width="{w + 18}" height="6" rx="3" fill="{frame}"/>')


def _base(wall, wall2, floor, floor2, pattern=""):
    planks = "".join(f'<path d="M{px},{FLOOR_Y} L{px * 1.5 - 100},{H}" stroke="{floor2}" stroke-width="1.5"/>'
                     for px in range(40, 400, 60))
    return (f'<rect width="{W}" height="{FLOOR_Y}" fill="url(#wall)"/>{pattern}'
            f'<rect y="{FLOOR_Y}" width="{W}" height="{H - FLOOR_Y}" fill="{floor}"/>{planks}'
            f'<rect y="{FLOOR_Y - 5}" width="{W}" height="7" fill="{floor2}"/>'), \
           (f'<linearGradient id="wall" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{wall}"/>'
            f'<stop offset="1" stop-color="{wall2}"/></linearGradient>')


def _dots(color, opacity=0.5):
    return "".join(f'<circle cx="{20 + c * 40 + (r % 2) * 20}" cy="{18 + r * 30}" r="2.6" fill="{color}" fill-opacity="{opacity}"/>'
                   for r in range(5) for c in range(10))


def _stripes(color, opacity=0.35):
    return "".join(f'<rect x="{x}" width="14" height="{FLOOR_Y}" fill="{color}" fill-opacity="{opacity}"/>' for x in range(10, 400, 42))


GLOW = '<radialGradient id="glow"><stop offset="0" stop-color="#FFD98A" stop-opacity=".75"/><stop offset="1" stop-color="#FFD98A" stop-opacity="0"/></radialGradient>'
SUN = '<circle cx="{x}" cy="{y}" r="15" fill="#FFD75E"/><circle cx="{x}" cy="{y}" r="22" fill="#FFD75E" fill-opacity=".3"/>'
HILLS = '<ellipse cx="170" cy="125" rx="60" ry="22" fill="#9BD49A"/><ellipse cx="235" cy="128" rx="55" ry="20" fill="#7FC78A"/>'


def _scene_01():  # 햇살 꽃방 — 대표 방
    base, defs = _base("#FFF4CC", "#FFE7A8", "#F3C688", "#DDA765", _dots("#FFFFFF", 0.8))
    win = _window(150, 28, 100, 84, "#BFE6FF", "#FFFFFF", SUN.format(x=226, y=52) + HILLS
                  + '<circle cx="168" cy="112" r="4" fill="#F0627E"/><circle cx="190" cy="116" r="4" fill="#F6B03C"/><circle cx="215" cy="114" r="4" fill="#F27A9B"/>')
    light = '<polygon points="150,112 250,112 300,250 110,250" fill="#FFFFFF" fill-opacity=".22"/>'
    garland = "".join(f'<circle cx="{30 + i * 34}" cy="{14 + (i % 2) * 6}" r="5" fill="{c}"/>'
                      for i, c in enumerate(["#F0627E", "#FFD75E", "#F27A9B", "#FFFFFF", "#F0627E", "#FFD75E", "#F27A9B", "#FFFFFF", "#F0627E", "#FFD75E", "#F27A9B"]))
    props = (rug(200, 214, 1.15) + flower_pot(62, 190, 1.35) + flower_pot(112, 178, 0.95, petal="#F6B03C")
             + chair(318, 204, 1.2) + flower_pot(262, 112 + 2, 0.55, petal="#F27A9B", pot="#E9B58C") + tulips(354, 226, 0.9))
    return defs, base + garland + win + light + props


def _scene_02():  # 봄빛 찻방
    base, defs = _base("#FFE6EE", "#FFD3E0", "#F2D4B4", "#DDB48A", _stripes("#FFFFFF", 0.45))
    win = _window(40, 30, 90, 80, "#CDEBFF", "#FFFFFF", SUN.format(x=108, y=52) + '<ellipse cx="80" cy="120" rx="60" ry="20" fill="#A9DCA6"/>')
    props = (rug(210, 218, 1.1, fill="#FFF1D6", edge="#F2C58B", motif="#F29DB4") + table(210, 210, 1.25)
             + teapot(196, 172, 1.0) + teacup(236, 173, 0.9, band="#F29DB4")
             + flower_pot(330, 196, 1.25, petal="#E9546B", pot="#F4F0FA") + chair(120, 206, 1.0, wood="#C99670"))
    return defs, base + win + props


def _scene_03():  # 달빛 책방 — 대표 방
    base, defs = _base("#272C5A", "#3A3F78", "#4B416E", "#352C52", _dots("#8E94D6", 0.25))
    stars = "".join(f'<circle cx="{cx}" cy="{cy}" r="1.6" fill="#FFFFFF"/>' for cx, cy in ((240, 40), (262, 58), (300, 36), (318, 66), (286, 84), (250, 92)))
    moon = '<circle cx="296" cy="56" r="17" fill="#FFF3B8"/><circle cx="304" cy="50" r="15" fill="#1B2350"/>'
    win = _window(230, 26, 100, 86, "#1B2350", "#6C6FA8", stars + moon + '<ellipse cx="280" cy="122" rx="70" ry="16" fill="#2F3B7A"/>')
    beam = '<polygon points="230,112 330,112 300,250 150,250" fill="#BFC8FF" fill-opacity=".10"/>'
    props = (bookshelf(74, 196, 1.25) + bookshelf(160, 184, 0.72, wood="#6A4630")
             + rug(250, 222, 1.0, fill="#5A5FA8", edge="#8E94D6", motif="#FFF3B8") + table(262, 214, 1.0, top="#8A6A52", leg="#5E4334", w=40)
             + open_book(254, 181, 0.85) + candle(292, 184, 0.9) + cushion(350, 228, 1.0, fill="#7C80C4"))
    return defs + GLOW, base + win + beam + props


def _scene_04():  # 고요한 찻방
    base, defs = _base("#E3EBDD", "#D2DDC9", "#BFAE96", "#A3927A")
    win = _window(260, 34, 96, 74, "#F3E6CF", "#8E7B64", '<circle cx="330" cy="92" r="16" fill="#F2B880"/><ellipse cx="300" cy="118" rx="70" ry="18" fill="#B9C9A6"/>')
    scroll = '<rect x="60" y="30" width="46" height="78" rx="3" fill="#F7F2E6" stroke="#8E7B64" stroke-width="2"/><path d="M72,90 Q83,50 94,62" stroke="#7FA37A" stroke-width="3" fill="none"/>'
    props = (table(200, 214, 1.3, top="#9C7B5E", leg="#7A5C44") + teacup(182, 175, 0.95) + teapot(224, 176, 0.95, body="#C9D8B6", trim="#8FA57A")
             + cushion(112, 224, 1.2) + cushion(290, 224, 1.2, fill="#D9CDB8"))
    return defs, base + win + scroll + props


def _scene_05():  # 유리 온실
    base, defs = _base("#D9F3F0", "#BFE8E2", "#CFE6C4", "#A9CDA0")
    panes = "".join(f'<path d="M{x},0 V{FLOOR_Y}" stroke="#FFFFFF" stroke-width="4"/>' for x in range(50, 400, 60)) \
            + f'<path d="M0,56 H{W} M0,112 H{W}" stroke="#FFFFFF" stroke-width="4"/>' \
            + '<path d="M0,56 L200,6 L400,56" stroke="#FFFFFF" stroke-width="5" fill="none"/>' \
            + SUN.format(x=330, y=34) + '<circle cx="80" cy="150" r="26" fill="#9BD49A" fill-opacity=".7"/><circle cx="350" cy="146" r="30" fill="#8CCB95" fill-opacity=".7"/>'
    props = (tree(70, 206, 1.25) + tulips(150, 214, 1.2) + hydrangea(214, 206, 1.25) + tulips(270, 222, 1.0) + chair(334, 208, 1.1))
    return defs, base + panes + props


def _scene_06():  # 꽃이 핀 서재
    base, defs = _base("#F0E2CC", "#E6D2B4", "#B88B62", "#996F4A", _stripes("#FFFFFF", 0.25))
    win = _window(250, 30, 90, 80, "#FCE9C8", "#8A5A34", '<circle cx="318" cy="56" r="13" fill="#FFD27A"/><ellipse cx="295" cy="120" rx="60" ry="18" fill="#C7D9A8"/>')
    props = (rug(226, 224, 0.95, fill="#EAD9F5", edge="#B79BEA", motif="#8FA8F0") + bookshelf(86, 198, 1.3, door=True)
             + table(226, 214, 1.05, top="#D9B48A", leg="#9A6B44", w=42) + open_book(214, 180, 0.8, mark="#F6B03C")
             + hydrangea(254, 184, 0.85) + hydrangea(340, 212, 1.3))
    return defs, base + win + props


def _scene_home():  # 내 방
    base, defs = _base("#FFEBDD", "#FFDCC8", "#F1CBA4", "#D9AC80", _dots("#FFFFFF", 0.7))
    win = _window(250, 30, 96, 78, "#C8E9FF", "#FFFFFF", SUN.format(x=322, y=52) + '<ellipse cx="298" cy="118" rx="64" ry="18" fill="#A9DCA6"/>')
    frame = '<rect x="70" y="40" width="52" height="40" rx="4" fill="#FFFFFF" stroke="#E7B9A0" stroke-width="3"/><circle cx="96" cy="60" r="9" fill="#F7B7C6"/>'
    props = bed(110, 214, 1.15) + rug(270, 224, 0.95, fill="#FFF4D6", edge="#F2C58B", motif="#F7B7C6") + flower_pot(352, 202, 1.0, petal="#F27A9B") + watering_can(262, 218, 1.0)
    return defs, base + win + frame + props


def _compose(wall, wall2, floor, floor2, pattern, win, props):
    base, defs = _base(wall, wall2, floor, floor2, pattern)
    return defs + GLOW, base + win + props


NIGHT = ('<circle cx="{x}" cy="{y}" r="13" fill="#FFF3B8"/><circle cx="{x2}" cy="{y2}" r="11.5" fill="{sky}"/>'
         '<circle cx="{sx}" cy="{sy}" r="1.5" fill="#FFF"/><circle cx="{sx2}" cy="{sy2}" r="1.5" fill="#FFF"/>')


def _win_day(x, frame="#FFFFFF", sky="#C8E9FF"):
    return _window(x, 30, 90, 78, sky, frame, SUN.format(x=x + 66, y=52) + f'<ellipse cx="{x + 45}" cy="118" rx="62" ry="18" fill="#A9DCA6"/>')


def _win_night(x, frame="#6C6FA8", sky="#1B2350"):
    return _window(x, 30, 90, 78, sky, frame, NIGHT.format(x=x + 62, y=56, x2=x + 68, y2=51, sky=sky, sx=x + 18, sy=46, sx2=x + 34, sy2=78))


def _win_dusk(x, frame="#8E7B64", sky="#F6E3C8"):
    return _window(x, 30, 90, 78, sky, frame, f'<circle cx="{x + 64}" cy="88" r="15" fill="#F2B880"/><ellipse cx="{x + 45}" cy="118" rx="62" ry="18" fill="#B9C9A6"/>')


# 확장 방 07~18: 공통 스타일 구성. 화분이 놓이는 오른쪽 앞 바닥은 비워 둔다.
def _scene_07():
    return _compose("#FFF6D8", "#FFEBB0", "#EBCB9A", "#D2AC74", _dots("#FFFFFF", .8), _win_day(250),
                    bookshelf(70, 196, 1.15, wood="#B8895C") + bookshelf(150, 188, 0.85, wood="#C99A6C") + table(210, 206, .8) + open_book(206, 180, .7, mark="#5C9BD6"))


def _scene_08():
    return _compose("#F6F8E2", "#E9EFC8", "#D8B383", "#BC9462", _stripes("#FFFFFF", .35), _win_day(60),
                    tree(190, 196, 1.0) + table(120, 208, .9, top="#D9B48A", leg="#9A6B44") + chair(60, 212, 1.1) + chair(236, 192, .85))


def _scene_09():
    return _compose("#FFFBD1", "#FFF2A6", "#E8D9A8", "#CDBB82", _dots("#FFFFFF", .9), _win_day(240, sky="#D6F0FF"),
                    tree(60, 204, 1.15) + table(160, 208, 1.0) + teacup(150, 177, .8, band="#F6B03C") + chair(92, 214, .95) + chair(222, 196, .8))


def _scene_10():
    return _compose("#FFE3EA", "#FFCBD9", "#F0D0BC", "#D9AE96", _stripes("#FFFFFF", .5), _win_day(150),
                    flower_pot(56, 200, 1.25, petal="#E9546B", pot="#F4F0FA") + flower_pot(104, 190, .9, petal="#F27A9B", pot="#F4F0FA")
                    + table(196, 212, 1.0, top="#FFF1F4", leg="#E58FA6") + teapot(184, 180, .8) + teacup(214, 181, .75, band="#E9546B"))


def _scene_11():
    return _compose("#1F2547", "#2F3663", "#3B3557", "#29243F", _dots("#8E94D6", .2), _win_night(150),
                    bookshelf(64, 198, 1.2, wood="#5E4334") + cushion(150, 216, 1.0, fill="#6A6FB8") + candle(200, 204, .9) + open_book(150, 206, .6))


def _scene_12():
    return _compose("#3A2646", "#4E335C", "#4A3A4E", "#35283A", _dots("#D9A8E6", .18), _win_night(60, frame="#8A6A9A", sky="#24183A"),
                    table(190, 210, 1.05, top="#8A6A52", leg="#5E4334") + teacup(176, 177, .8, band="#D9A8E6") + teapot(206, 178, .75, body="#C9A8D8", trim="#8A6A9A")
                    + candle(232, 180, .7) + cushion(96, 220, 1.0, fill="#8A6A9A"))


def _scene_13():
    return _compose("#16323A", "#1F4650", "#2E4A46", "#203633", _dots("#8EE0D0", .18), _win_night(250, frame="#4E8A86", sky="#0F2430"),
                    tulips(60, 208, 1.2) + hydrangea(120, 200, 1.2) + flower_pot(180, 196, 1.0, petal="#F27A9B") + tulips(226, 190, .8) + candle(150, 222, .7))


def _scene_14():
    return _compose("#ECE6F7", "#DDD3F0", "#C4B3A6", "#A8968A", _stripes("#FFFFFF", .3), _win_dusk(250, frame="#8A7AA8", sky="#F3E6F7"),
                    bookshelf(64, 198, 1.15, wood="#7A6A8A", door=True) + hydrangea(140, 204, 1.2) + table(200, 208, .85, top="#D9CDE8", leg="#8A7AA8") + open_book(196, 181, .65) + hydrangea(226, 182, .6))


def _scene_15():
    return _compose("#EFE6D6", "#E2D4BC", "#B79A78", "#9A7E5E", "", _win_dusk(150),
                    bookshelf(60, 198, 1.15, wood="#8A6240", door=True) + tree(266, 172, .7) + chair(126, 214, 1.0, wood="#8A6240") + table(196, 210, .8, top="#C9A77A", leg="#8A6240") + open_book(192, 184, .6, mark="#E9546B"))


def _scene_16():
    return _compose("#E1ECD9", "#CFE0C4", "#B49874", "#977C5A", _stripes("#FFFFFF", .25), _win_day(150, frame="#8A6A44", sky="#DCEFD6"),
                    tree(50, 204, 1.1) + bookshelf(110, 194, .9, wood="#8A6A44") + chair(196, 208, 1.0, wood="#9A744C") + open_book(150, 222, .6))


def _scene_17():
    return _compose("#E4F3FF", "#CDE7FB", "#E6CFA8", "#C9AE82", _dots("#FFFFFF", .9), _win_day(60),
                    table(190, 210, 1.1) + teapot(176, 177, .8, body="#BFE0F7", trim="#7FB6EE") + teacup(210, 178, .8, band="#7FB6EE")
                    + chair(110, 214, 1.05) + chair(250, 194, .8))


def _scene_18():
    return _compose("#E9EDE0", "#DCE3D2", "#C4AE9A", "#A8937E", "", _win_dusk(250),
                    flower_pot(60, 202, 1.2, petal="#E79AB0", pot="#EDE6DA") + table(166, 210, 1.05, top="#A88A70", leg="#7A5C44") + teacup(160, 177, .85, band="#E79AB0")
                    + cushion(96, 226, 1.0, fill="#D9CDB8") + flower_pot(226, 186, .7, petal="#F2B880", pot="#EDE6DA"))


SCENES = {"01": _scene_01, "02": _scene_02, "03": _scene_03, "04": _scene_04, "05": _scene_05, "06": _scene_06,
          "07": _scene_07, "08": _scene_08, "09": _scene_09, "10": _scene_10, "11": _scene_11, "12": _scene_12,
          "13": _scene_13, "14": _scene_14, "15": _scene_15, "16": _scene_16, "17": _scene_17, "18": _scene_18,
          "home": _scene_home}
REPRESENTATIVE = ("01", "03")


@lru_cache(maxsize=None)
def scene_svg(scene_id: str) -> str:
    defs, body = SCENES[scene_id]()
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img">'
            f'<defs>{defs}<clipPath id="frame"><rect width="{W}" height="{H}" rx="18"/></clipPath></defs>'
            f'<g clip-path="url(#frame)">{body}</g></svg>')


@lru_cache(maxsize=None)
def mascot_svg() -> str:
    """짝꿍 '새싹이' — 이 데모를 위해 직접 그린 안내 캐릭터."""
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" role="img">'
            '<path d="M50,26 Q50,12 62,8 Q64,20 50,26 Z" fill="#6DB868"/><path d="M50,26 Q48,14 36,12 Q36,23 50,26 Z" fill="#8ED081"/>'
            '<ellipse cx="50" cy="60" rx="34" ry="32" fill="#FFF6DF" stroke="#E7C98F" stroke-width="3"/>'
            '<circle cx="38" cy="56" r="4.5" fill="#4A3B33"/><circle cx="62" cy="56" r="4.5" fill="#4A3B33"/>'
            '<circle cx="39.5" cy="54.5" r="1.5" fill="#FFF"/><circle cx="63.5" cy="54.5" r="1.5" fill="#FFF"/>'
            '<ellipse cx="29" cy="66" rx="6" ry="3.5" fill="#F9B4C0"/><ellipse cx="71" cy="66" rx="6" ry="3.5" fill="#F9B4C0"/>'
            '<path d="M44,66 Q50,72 56,66" stroke="#4A3B33" stroke-width="2.5" fill="none" stroke-linecap="round"/></svg>')


def data_uri(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


def scene_uri(scene_id: str) -> str:
    return data_uri(scene_svg(scene_id))


def mascot_uri() -> str:
    return data_uri(mascot_svg())
