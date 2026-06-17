"""
墨乡 — 矿洞系统
楼层探索、矿石采集、敌人战斗、BOSS 战
"""
from __future__ import annotations
import random
from dataclasses import dataclass, field
from typing import Optional

# ═══════════════════════════════════════════
# 矿石定义
# ═══════════════════════════════════════════
@dataclass
class Ore:
    id: str
    name: str
    value: int          # 售价
    rarity: float       # 出现概率
    min_depth: int = 1  # 最低出现楼层

ORES = [
    Ore("copper",    "铜矿",   15, 0.40, 1),
    Ore("quartz",    "石英",   25, 0.25, 1),
    Ore("iron",      "铁矿",   45, 0.20, 21),
    Ore("ruby",      "红宝石", 120, 0.03, 41),
    Ore("gold",      "金矿",   80, 0.08, 61),
    Ore("moonstone", "月光石", 200, 0.02, 61),
    Ore("obsidian",  "黑曜石", 180, 0.05, 81),
    Ore("shadow",    "暗影矿", 250, 0.03, 81),
    Ore("dragon_jade","龙玉",  500, 0.01, 101),
]

# ═══════════════════════════════════════════
# 敌人定义
# ═══════════════════════════════════════════
@dataclass
class Enemy:
    id: str
    name: str
    hp: int
    atk: int
    defense: int = 0
    gold: int = 0
    drops: list[tuple[str, float]] = field(default_factory=list)  # (ore_id, probability)

ENEMIES = [
    # 浅层 1-20
    Enemy("rock_crab",  "岩蟹",   12, 3,  0, 10, [("copper", 0.30)]),
    Enemy("slime",      "史莱姆", 8,  2,  0, 5,  [("copper", 0.20)]),
    Enemy("bat",        "蝙蝠",   10, 4,  0, 8,  [("quartz", 0.15)]),
    # 冰窟 21-40
    Enemy("ice_slime",  "冰史莱姆", 15, 5,  2, 15, [("iron", 0.20), ("quartz", 0.25)]),
    Enemy("frost_bat",  "霜蝠",     18, 6,  1, 18, [("iron", 0.25)]),
    # 熔岩 41-60
    Enemy("lava_crab",  "熔岩蟹",   25, 8,  3, 30, [("iron", 0.30), ("ruby", 0.05)]),
    Enemy("fire_slime", "火焰史莱姆",20, 10, 2, 25, [("iron", 0.25), ("ruby", 0.03)]),
    # 晶窟 61-80
    Enemy("crystal_golem","水晶魔像",35, 12, 5, 50, [("gold", 0.20), ("moonstone", 0.05)]),
    # 幽境 81-100
    Enemy("shadow_knight","暗影骑士",50, 15, 8, 80, [("obsidian", 0.15), ("shadow", 0.05)]),
    # 深渊 101-120
    Enemy("void_drake","虚空幼龙",  65, 20, 10, 120, [("gold", 0.20), ("dragon_jade", 0.03)]),
]

# BOSS 定义
BOSSES = {
    20: Enemy("mud_behemoth", "泥岩巨兽", 80,  8,  5, 100, [("copper", 1.0), ("quartz", 0.5)]),
    40: Enemy("ice_queen",    "冰霜女王", 120, 12, 8, 200, [("iron", 0.8), ("quartz", 0.5)]),
    60: Enemy("lava_lord",    "熔岩君主", 180, 15, 10, 500, [("iron", 1.0), ("ruby", 0.3)]),
    80: Enemy("crystal_king", "水晶之王", 400, 20, 15, 800, [("gold", 0.5), ("moonstone", 0.3)]),
    100:Enemy("shadow_lord",  "暗影君主", 600, 25, 18, 1500,[("obsidian", 0.5), ("shadow", 0.2)]),
    120:Enemy("abyss_dragon", "深渊龙王", 900, 30, 20, 3000,[("dragon_jade", 0.3), ("gold", 0.8)]),
}

# 区域定义
REGIONS = [
    (1,  20, "浅层",     "🪨"),
    (21, 40, "冰窟",     "❄️"),
    (41, 60, "熔岩",     "🔥"),
    (61, 80, "晶窟",     "💎"),
    (81, 100,"幽境",     "🌑"),
    (101,120,"深渊",     "🐉"),
]

def get_region(floor: int) -> tuple[int, int, str, str]:
    for lo, hi, name, icon in REGIONS:
        if lo <= floor <= hi:
            return (lo, hi, name, icon)
    return (1, 20, "浅层", "🪨")

# ═══════════════════════════════════════════
# 矿洞状态
# ═══════════════════════════════════════════
@dataclass
class MineState:
    current_floor: int = 1
    max_floor: int = 1        # 到达过的最深层
    grid: list[list[str]] = field(default_factory=list)  # 6x6 网格
    player_x: int = 3
    player_y: int = 0
    floor_cleared: bool = False
    enemies_defeated: dict[str, int] = field(default_factory=dict)  # enemy_id → kill count

    def __post_init__(self):
        if not self.grid:
            self.generate_floor()

    def generate_floor(self):
        """生成当前楼层 6x6 网格"""
        floor = self.current_floor
        grid = []
        for y in range(6):
            row = []
            for x in range(6):
                if x == self.player_x and y == self.player_y:
                    row.append("P")  # 玩家
                    continue
                r = random.random()
                if r < 0.25:
                    row.append("R")  # 岩石/矿石
                elif r < 0.45 and floor >= 2:
                    row.append("E")  # 敌人
                else:
                    row.append(".")  # 空地
            grid.append(row)

        # 保证下楼点在最底行
        if floor % 5 != 0:  # 非BOSS层
            grid[5][3] = "D"  # 下楼

        # BOSS 层生成 BOSS
        if floor in BOSSES:
            grid[2][3] = "B"

        self.grid = grid

    def to_dict(self) -> dict:
        return {
            "current_floor": self.current_floor,
            "max_floor": self.max_floor,
            "grid": self.grid,
            "floor_cleared": self.floor_cleared,
            "region": get_region(self.current_floor),
            "enemies_defeated": self.enemies_defeated,
        }

    @classmethod
    def from_dict(cls, data: dict) -> MineState:
        ms = cls()
        ms.current_floor = data.get("current_floor", 1)
        ms.max_floor = data.get("max_floor", 1)
        ms.grid = data.get("grid", [])
        ms.floor_cleared = data.get("floor_cleared", False)
        ms.enemies_defeated = data.get("enemies_defeated", {})
        if not ms.grid:
            ms.generate_floor()
        return ms


# ═══════════════════════════════════════════
# 采矿操作
# ═══════════════════════════════════════════

MINE_STAMINA_COST = 2
ATTACK_STAMINA_COST = 3

def available_ores(floor: int) -> list[Ore]:
    """当前楼层可出现的矿石"""
    return [o for o in ORES if o.min_depth <= floor]

def random_ore(floor: int) -> Optional[Ore]:
    """随机挖矿"""
    candidates = available_ores(floor)
    if not candidates:
        return None
    weights = [o.rarity for o in candidates]
    total = sum(weights)
    r = random.random() * total
    acc = 0
    for o, w in zip(candidates, weights):
        acc += w
        if r <= acc:
            return o
    return candidates[-1]

def random_enemy(floor: int) -> Optional[Enemy]:
    """随机敌人"""
    lo, hi, _, _ = get_region(floor)
    candidates = []
    for e in ENEMIES:
        # 简单匹配：根据区域
        e_floor = 1
        if "ice" in e.id or "frost" in e.id:
            e_floor = 25
        elif "lava" in e.id or "fire" in e.id:
            e_floor = 45
        elif "crystal" in e.id:
            e_floor = 65
        elif "shadow" in e.id:
            e_floor = 85
        elif "void" in e.id:
            e_floor = 105
        if lo <= e_floor <= hi:
            candidates.append(e)
    if not candidates:
        candidates = [ENEMIES[0]]  # fallback
    return random.choice(candidates)


def mine_action(stamina: int, floor: int) -> dict:
    """采矿操作：返回结果"""
    if stamina < MINE_STAMINA_COST:
        return {"error": "体力不足", "stamina_cost": 0}

    ore = random_ore(floor)
    if ore:
        return {
            "stamina_cost": MINE_STAMINA_COST,
            "found": ore.id,
            "name": ore.name,
            "value": ore.value,
        }
    else:
        return {
            "stamina_cost": MINE_STAMINA_COST,
            "found": None,
            "name": "石头",
            "value": 2,
        }


def combat_action(player_hp: int, player_atk: int, enemy: Enemy) -> dict:
    """
    简单回合制战斗。玩家先攻。
    返回: {win, hp_lost, enemy_hp_left, gold, drops}
    """
    e_hp = enemy.hp
    e_atk = enemy.atk
    e_def = enemy.defense
    p_hp = player_hp

    while e_hp > 0 and p_hp > 0:
        # 玩家攻击
        dmg = max(1, random.randint(player_atk - 2, player_atk + 2) - e_def)
        e_hp -= dmg
        if e_hp <= 0:
            break
        # 敌人攻击
        dmg = max(1, random.randint(e_atk - 1, e_atk + 1))
        p_hp -= dmg

    hp_lost = player_hp - p_hp
    win = e_hp <= 0

    drops = []
    gold = 0
    if win:
        gold = enemy.gold
        for ore_id, prob in enemy.drops:
            if random.random() < prob:
                drops.append(ore_id)

    return {
        "win": win,
        "hp_lost": max(0, hp_lost),
        "gold": gold,
        "drops": drops,
        "enemy_id": enemy.id,
        "enemy_name": enemy.name,
    }


def descend(floor: int, max_floor: int, defeated_bosses: dict = None) -> dict:
    """下楼"""
    new_floor = floor + 1
    if new_floor > 120:
        return {"error": "已是深渊底部", "new_floor": 120}

    # BOSS 层未击败不能继续
    boss_floor = (floor // 20) * 20
    if boss_floor > 0 and floor == boss_floor:
        if not defeated_bosses or not defeated_bosses.get(str(boss_floor)):
            return {"error": f"必须先击败第{boss_floor}层BOSS！", "new_floor": floor}

    return {
        "new_floor": new_floor,
        "max_floor": max(max_floor, new_floor),
        "region": get_region(new_floor),
    }
