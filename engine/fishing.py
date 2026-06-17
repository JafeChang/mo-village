"""
墨乡 — 钓鱼系统
钓点、鱼种、季节天气影响
"""
from __future__ import annotations
import random
from dataclasses import dataclass
from typing import Optional

# ═══════════════════════════════════════════
# 鱼种定义
# ═══════════════════════════════════════════
@dataclass
class Fish:
    id: str
    name: str
    value: int            # 售价
    difficulty: int       # 1-5: 1=easy, 5=legendary
    seasons: list[str]    # spring/summer/autumn/winter
    weathers: list[str]   # sunny/rainy/stormy 或空=全部
    min_hour: int = 6
    max_hour: int = 26
    special: str = ""     # 特殊条件描述

FISH = [
    # === 溪流 creek ===
    Fish("carp",        "鲫鱼",   15, 1, ["spring","summer","autumn"], []),
    Fish("chub",        "鲢鱼",   25, 1, ["spring","summer","autumn","winter"], []),
    Fish("catfish_c",   "鲶鱼",   40, 2, ["spring","summer"], ["rainy"]),
    Fish("trout",       "鳟鱼",   35, 2, ["spring","autumn"], ["sunny"]),
    Fish("eel",         "鳗鱼",   80, 3, ["spring","summer"], ["rainy"], 18, 26),
    Fish("dragon_fish", "龙鱼",   500,5, ["summer"], ["stormy"], special="传说"),

    # === 池塘 pond ===
    Fish("snail",       "田螺",   12, 1, ["spring","summer","autumn"], []),
    Fish("frog",        "青蛙",   20, 1, ["spring","summer"], ["rainy"]),
    Fish("loach",       "泥鳅",   15, 1, ["spring","summer","autumn"], []),
    Fish("turtle",      "乌龟",   120,3, ["summer","autumn"], ["sunny"]),
    Fish("gold_turtle", "金甲龟", 450,5, ["autumn"], ["sunny"], special="传说"),

    # === 江河 river ===
    Fish("bass",        "鲈鱼",   60, 2, ["spring","summer","autumn"], []),
    Fish("salmon",      "三文鱼", 75, 2, ["summer","autumn"], []),
    Fish("sturgeon",    "鲟鱼",   150,3, ["summer","autumn"], ["rainy"]),
    Fish("pike",        "梭鱼",   100,3, ["spring","autumn"], []),
    Fish("river_dragon","江龙",   550,5, ["summer"], ["stormy"], special="传说"),

    # === 矿洞暗河 mine_water ===
    Fish("cave_blind",  "洞穴盲鱼",100,2, ["spring","summer","autumn","winter"], []),
    Fish("glow_fish",   "荧光鱼",  180,3, ["spring","summer","autumn","winter"], []),
    Fish("cave_eel",    "深渊鳗",  300,4, ["spring","summer","autumn","winter"], []),
    Fish("abyss_snake", "深渊巨蟒",800,5, ["spring","summer","autumn","winter"], [], special="传说"),

    # === 瀑布 waterfall ===
    Fish("rock_eel",    "岩鳗",   130,3, ["spring","summer"], []),
    Fish("waterfall_carp","瀑布鲤",90, 2, ["spring","summer","autumn"], []),
    Fish("jade_dragon", "翠龙",   600,5, ["spring"], ["rainy"], special="传说"),
]

# ═══════════════════════════════════════════
# 钓点定义
# ═══════════════════════════════════════════
FISHING_SPOTS = {
    "creek":     {"name": "溪流", "fish": ["carp","chub","catfish_c","trout","eel","dragon_fish"]},
    "pond":      {"name": "池塘", "fish": ["snail","frog","loach","turtle","gold_turtle"]},
    "river":     {"name": "江河", "fish": ["bass","salmon","sturgeon","pike","river_dragon"]},
    "mine_water": {"name": "矿洞暗河","fish": ["cave_blind","glow_fish","cave_eel","abyss_snake"]},
    "waterfall": {"name": "瀑布", "fish": ["rock_eel","waterfall_carp","jade_dragon"]},
}

FISH_BY_ID = {f.id: f for f in FISH}

# ═══════════════════════════════════════════
# 钓鱼操作
# ═══════════════════════════════════════════
FISHING_STAMINA_COST = 5


def available_fish(spot_id: str, season: str, weather: str, hour: int) -> list[Fish]:
    """返回当前钓点可钓的鱼"""
    spot = FISHING_SPOTS.get(spot_id)
    if not spot:
        return []
    candidates = []
    for fid in spot["fish"]:
        f = FISH_BY_ID.get(fid)
        if not f:
            continue
        if season not in f.seasons:
            continue
        if f.weathers and weather not in f.weathers:
            continue
        if hour < f.min_hour or hour > f.max_hour:
            continue
        candidates.append(f)
    return candidates


def fish_action(spot_id: str, season: str, weather: str, hour: int, stamina: int) -> dict:
    """
    钓鱼操作。简单概率模型，不需要小游戏。
    返回: {fish_id, name, value, difficulty, stamina_cost}
    """
    if stamina < FISHING_STAMINA_COST:
        return {"error": "体力不足", "stamina_cost": 0}

    candidates = available_fish(spot_id, season, weather, hour)
    if not candidates:
        return {"error": "这个季节/天气没有鱼", "stamina_cost": FISHING_STAMINA_COST, "fish": None}

    # 难度越低越容易上钩
    weights = [1.0 / f.difficulty for f in candidates]
    total = sum(weights)
    r = random.random() * total
    acc = 0
    for f, w in zip(candidates, weights):
        acc += w
        if r <= acc:
            return {
                "stamina_cost": FISHING_STAMINA_COST,
                "fish_id": f.id,
                "name": f.name,
                "value": f.value,
                "difficulty": f.difficulty,
            }
    f = candidates[-1]
    return {
        "stamina_cost": FISHING_STAMINA_COST,
        "fish_id": f.id,
        "name": f.name,
        "value": f.value,
        "difficulty": f.difficulty,
    }
