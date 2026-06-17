"""
墨乡 — 畜牧系统
畜舍、动物、喂养、放牧、产品收集
"""
from __future__ import annotations
import random
from dataclasses import dataclass, field
from typing import Optional

# ═══════════════════════════════════════════
# 动物定义
# ═══════════════════════════════════════════
@dataclass
class Animal:
    id: str
    name: str
    barn_type: str          # "coop" | "barn"
    price: int              # 购买价格
    product: str            # 产出物ID
    product_name: str       # 产出物名称
    product_value: int      # 产出物售价
    product_days: int = 1   # 几天产一次

    def to_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name,
            "barn_type": self.barn_type, "price": self.price,
            "product": self.product, "product_name": self.product_name,
            "product_value": self.product_value, "product_days": self.product_days,
        }

ANIMALS = [
    # === 鸡舍 ===
    Animal("chicken",    "鸡",    "coop", 800,  "egg",        "鸡蛋",   25, 1),
    Animal("quail",      "鹌鹑",  "coop", 500,  "quail_egg",  "鹌鹑蛋", 20, 1),
    Animal("duck",       "鸭",    "coop", 1200, "duck_egg",   "鸭蛋",   40, 2),
    Animal("goose",      "鹅",    "coop", 1500, "goose_egg",  "鹅蛋",   50, 2),
    Animal("rabbit",     "兔",    "coop", 2000, "rabbit_fur", "兔毛",   80, 3),

    # === 牲口棚 ===
    Animal("cow",        "牛",    "barn", 1500, "milk",       "牛奶",   50, 1),
    Animal("goat",       "山羊",  "barn", 4000, "goat_milk",  "羊奶",   70, 2),
    Animal("sheep",      "绵羊",  "barn", 8000, "wool",       "羊毛",   120, 3),
    Animal("pig",        "猪",    "barn", 16000,"truffle",    "松露",   600, 2),
    Animal("yak",        "牦牛",  "barn", 5000, "yak_milk",   "牦牛奶", 60, 2),
]

ANIMALS_BY_ID = {a.id: a for a in ANIMALS}

# 饲料
FEED_TYPES = {
    "hay":      {"name": "干草",    "price": 50,  "effect": 1.0},
    "premium":  {"name": "精饲料",  "price": 200, "effect": 1.5},
    "vitality": {"name": "活力饲料","price": 250, "effect": 1.0, "speed": 1},  # 产出-1天
    "heal":     {"name": "滋补饲料","price": 300, "effect": 1.0, "heal": True},
}


# ═══════════════════════════════════════════
# 畜舍
# ═══════════════════════════════════════════
@dataclass
class Barn:
    barn_type: str              # "coop" | "barn"
    level: int = 1              # 1-3
    capacity: int = 6           # 最大动物数
    animals: list[dict] = field(default_factory=list)  # [{id, name, happiness, fed, product_timer, sick}]

    def to_dict(self) -> dict:
        return {
            "barn_type": self.barn_type,
            "level": self.level,
            "capacity": self.capacity,
            "animals": self.animals,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Barn:
        b = cls(
            barn_type=data.get("barn_type", "coop"),
            level=data.get("level", 1),
            capacity=data.get("capacity", 6),
        )
        b.animals = data.get("animals", [])
        return b


BARN_COSTS = {
    "coop":  {"name": "鸡舍",  "money": 4000,  "materials": {"wood": 100, "bamboo": 50}},
    "barn":  {"name": "牲口棚","money": 6000,  "materials": {"wood": 150, "iron": 20}},
}

# ═══════════════════════════════════════════
# 畜牧操作
# ═══════════════════════════════════════════

def build_barn(barn_type: str, money: int, inventory: dict) -> dict:
    """建造畜舍"""
    cost = BARN_COSTS.get(barn_type)
    if not cost:
        return {"error": "未知畜舍类型"}

    if money < cost["money"]:
        return {"error": f"需要{cost['money']}文，只有{money}文"}

    for mat, need in cost["materials"].items():
        if inventory.get(mat, 0) < need:
            return {"error": f"需要{mat}×{need}，背包只有{inventory.get(mat,0)}"}

    # 扣钱扣材料
    for mat, need in cost["materials"].items():
        inventory[mat] = inventory.get(mat, 0) - need

    return {
        "built": barn_type,
        "name": cost["name"],
        "money_cost": cost["money"],
    }


def buy_animal(barn: Barn, animal_id: str, money: int) -> dict:
    """购买动物"""
    animal = ANIMALS_BY_ID.get(animal_id)
    if not animal:
        return {"error": "未知动物"}
    if animal.barn_type != barn.barn_type:
        return {"error": f"{animal.name}需要{BARN_COSTS[animal.barn_type]['name']}"}
    if len(barn.animals) >= barn.capacity:
        return {"error": f"畜舍已满({barn.capacity}只)"}
    if money < animal.price:
        return {"error": f"需要{animal.price}文，只有{money}文"}

    barn.animals.append({
        "id": f"{animal.id}_{len(barn.animals)+1}",
        "animal_id": animal.id,
        "name": animal.name,
        "happiness": 100,       # 0-255
        "fed": False,
        "product_timer": animal.product_days,
        "sick": False,
        "grazing": False,
    })
    return {
        "bought": animal.name,
        "money_cost": animal.price,
        "total_animals": len(barn.animals),
    }


def feed_animals(barn: Barn, feed_type: str, inventory: dict) -> dict:
    """喂食"""
    feed = FEED_TYPES.get(feed_type)
    if not feed:
        return {"error": "未知饲料类型"}

    have = inventory.get(feed_type, 0)
    if have <= 0:
        return {"error": f"背包没有{feed['name']}"}

    fed_count = 0
    for a in barn.animals:
        if not a["fed"]:
            a["fed"] = True
            a["happiness"] = min(255, a["happiness"] + int(60 * feed["effect"]))
            if feed.get("speed"):
                a["product_timer"] = max(0, a["product_timer"] - 1)
            if feed.get("heal"):
                a["sick"] = False
            fed_count += 1
            have -= 1
            if have <= 0:
                break

    inventory[feed_type] = max(0, have)
    return {"fed": fed_count, "feed_used": feed["name"]}


def pet_animals(barn: Barn) -> dict:
    """抚摸所有动物"""
    petted = 0
    for a in barn.animals:
        if not a["sick"]:
            a["happiness"] = min(255, a["happiness"] + 10)
            petted += 1
    return {"petted": petted}


def graze_animals(barn: Barn, season: str, weather: str) -> dict:
    """放牧（春秋夏非雨天）"""
    if season == "winter":
        return {"error": "冬天不能放牧（牦牛除外）"}
    if weather in ("rainy", "stormy"):
        return {"error": "雨天不能放牧"}

    count = 0
    for a in barn.animals:
        if not a["sick"]:
            a["grazing"] = True
            a["happiness"] = min(255, a["happiness"] + 40)
            count += 1
    return {"grazing": count}


def collect_products(barn: Barn, inventory: dict) -> dict:
    """收集动物产品"""
    collected = {}
    for a in barn.animals:
        if a["sick"] or not a["fed"]:
            continue
        if a["product_timer"] <= 0:
            animal_def = ANIMALS_BY_ID.get(a["animal_id"])
            if animal_def:
                product = animal_def.product
                # 好感度加成
                bonus = 1
                if a["happiness"] >= 200:
                    bonus = 2  # fine quality
                if a["happiness"] >= 500:
                    bonus = 3  # excellent

                inventory[product] = inventory.get(product, 0) + bonus
                collected[animal_def.product_name] = collected.get(animal_def.product_name, 0) + bonus
                a["product_timer"] = animal_def.product_days
    if not collected:
        return {"collected": {}, "message": "没有可收集的产品"}
    return {"collected": collected}


def daily_animal_update(barn: Barn):
    """每日更新：产品计时、疾病"""
    for a in barn.animals:
        if a["product_timer"] > 0:
            a["product_timer"] -= 1
        a["fed"] = False
        a["grazing"] = False
        # 未喂食：降低好感度，可能生病
        if not a["fed"]:
            a["happiness"] = max(0, a["happiness"] - 20)
            if random.random() < 0.05:
                a["sick"] = True
