"""
墨乡 — 加工/烹饪/育种/采集/鱼塘 系统
"""
from __future__ import annotations
import random
from dataclasses import dataclass, field

# ═══════════════════════════════════════════
# 烹饪
# ═══════════════════════════════════════════

@dataclass
class Recipe:
    id: str
    name: str
    ingredients: dict[str, int]  # item_id → 数量
    stamina_restore: int = 0
    hp_restore: int = 0
    buff: str = ""              # 效果描述
    buff_type: str = ""         # mining/fishing/farming/defense/luck/speed
    buff_value: int = 0
    sell_price: int = 30

RECIPES = [
    Recipe("stir_fry",       "炒青菜",     {"cabbage": 1},    12, 0, "", "", 0, 35),
    Recipe("honey_tea",      "蜂蜜茶",     {"tea": 1, "honey": 1}, 15, 0, "", "", 0, 40),
    Recipe("egg_rice",       "蛋炒饭",     {"egg": 1, "rice": 1}, 25, 5, "", "", 0, 50),
    Recipe("roast_potato",   "烤土豆",     {"potato": 1},     20, 0, "", "", 0, 35),
    Recipe("roast_sweet_potato","烤红薯",  {"sweet_potato": 1}, 22, 0, "", "", 0, 40),
    Recipe("pumpkin_pie",    "南瓜饼",     {"pumpkin": 1, "wheat": 1}, 30, 0, "", "", 0, 55),
    Recipe("fish_soup",      "鱼汤",       {"carp": 1, "cabbage": 1}, 35, 10, "钓鱼+1", "fishing", 1, 60),
    Recipe("miner_lunch",    "矿工便当",   {"rice": 1, "egg": 1, "cabbage": 1}, 40, 0, "挖矿体力-20%", "mining", 20, 80),
    Recipe("braised_carp",   "红烧鲤鱼",   {"carp": 2, "radish": 1}, 40, 0, "钓鱼+2", "fishing", 2, 65),
    Recipe("feast",          "农家盛宴",   {"rice": 3, "egg": 3, "cabbage": 3, "milk": 2}, 80, 50, "全技能+2", "all", 2, 200),
]

RECIPES_BY_ID = {r.id: r for r in RECIPES}


def cook(recipe_id: str, inventory: dict) -> dict:
    """烹饪"""
    recipe = RECIPES_BY_ID.get(recipe_id)
    if not recipe:
        return {"error": "未知食谱"}

    # 检查材料
    for item, need in recipe.ingredients.items():
        if inventory.get(item, 0) < need:
            return {"error": f"缺少{item}×{need}"}

    # 消耗材料
    for item, need in recipe.ingredients.items():
        inventory[item] -= need

    return {
        "cooked": recipe.name,
        "stamina_restore": recipe.stamina_restore,
        "hp_restore": recipe.hp_restore,
        "buff": recipe.buff or None,
        "buff_type": recipe.buff_type or None,
        "buff_value": recipe.buff_value,
    }


# ═══════════════════════════════════════════
# 加工机
# ═══════════════════════════════════════════

@dataclass
class Machine:
    id: str
    name: str
    input_item: str     # 输入物品ID
    output_item: str    # 产出物品ID
    output_name: str    # 产出名称
    process_days: int = 2
    value_multiplier: float = 1.5
    cost: int = 1000    # 建造成本

MACHINES = [
    Machine("winery",     "酒坊",    "",      "wine",      "果酒",  3, 3.0,  2000),
    Machine("oil_press",  "油坊",    "",      "oil",       "油",    1, 2.0,  1500),
    Machine("smoker",     "烟熏机",  "",      "smoked_fish","熏鱼", 1, 2.0,  1500),
    Machine("mayo_maker", "蛋黄酱机","egg",  "mayo",      "蛋黄酱", 2, 2.5,  1200),
    Machine("cheese_maker","乳酪机", "milk", "cheese",    "乳酪",   2, 2.5,  1200),
    Machine("loom",       "织布机",  "wool", "cloth",     "布料",   2, 2.0,  1000),
    Machine("furnace",    "熔炉",    "",      "ingot",     "金属锭", 1, 1.5,  800),
]

MACHINES_BY_ID = {m.id: m for m in MACHINES}


# ═══════════════════════════════════════════
# 育种
# ═══════════════════════════════════════════

@dataclass
class SeedGene:
    crop_id: str
    sweetness: int = 50    # 0-100
    yield_rate: int = 50   # 0-100
    resistance: int = 50   # 0-100
    stability: int = 50    # 0-95
    mutation: int = 25     # 1-50
    stars: int = 1

    def to_dict(self) -> dict:
        return {
            "crop_id": self.crop_id,
            "sweetness": self.sweetness, "yield_rate": self.yield_rate,
            "resistance": self.resistance, "stability": self.stability,
            "mutation": self.mutation, "stars": self.stars,
        }

    @property
    def star_rating(self) -> int:
        total = self.sweetness + self.yield_rate + self.resistance
        if total >= 250: return 5
        if total >= 200: return 4
        if total >= 150: return 3
        if total >= 100: return 2
        return 1


def breed_seeds(parent1: SeedGene, parent2: SeedGene) -> SeedGene:
    """同种杂交育种"""
    # 子代 = 父母均值 ± 波动
    def inherit(a, b):
        mid = (a + b) // 2
        return max(0, min(100, mid + random.randint(-10, 10)))

    child = SeedGene(
        crop_id=parent1.crop_id,
        sweetness=inherit(parent1.sweetness, parent2.sweetness),
        yield_rate=inherit(parent1.yield_rate, parent2.yield_rate),
        resistance=inherit(parent1.resistance, parent2.resistance),
        stability=min(95, max(0, (parent1.stability + parent2.stability)//2 + 3)),
        mutation=max(1, min(50, (parent1.mutation + parent2.mutation)//2 + random.randint(-5, 5))),
    )

    # 变异概率
    mutation_chance = parent1.mutation + parent2.mutation
    if random.random() < mutation_chance / 200:
        attr = random.choice(["sweetness", "yield_rate", "resistance"])
        delta = random.randint(15, 30) * (1 if random.random() > 0.3 else -1)
        setattr(child, attr, max(0, min(100, getattr(child, attr) + delta)))

    child.stars = child.star_rating
    return child


# ═══════════════════════════════════════════
# 采集
# ═══════════════════════════════════════════

FORAGE_ITEMS = [
    {"id": "bamboo",     "name": "竹子",   "value": 10, "seasons": ["spring","summer","autumn"], "prob": 0.50},
    {"id": "wood",       "name": "木材",   "value": 5,  "seasons": ["spring","summer","autumn","winter"], "prob": 0.60},
    {"id": "herb",       "name": "草药",   "value": 30, "seasons": ["spring","summer","autumn"], "prob": 0.30},
    {"id": "mushroom",   "name": "野蘑菇", "value": 25, "seasons": ["autumn"], "prob": 0.35},
    {"id": "ginseng",    "name": "人参",   "value": 120,"seasons": ["autumn","winter"], "prob": 0.05},
    {"id": "wild_fruit", "name": "野果",   "value": 15, "seasons": ["summer"], "prob": 0.40},
    {"id": "pine_cone",  "name": "松果",   "value": 8,  "seasons": ["autumn","winter"], "prob": 0.30},
    {"id": "honey",      "name": "蜂蜜",   "value": 50, "seasons": ["spring","summer"], "prob": 0.10},
]


def forage(season: str, weather: str) -> dict:
    """采集"""
    weather_mod = {"sunny": 1.0, "rainy": 1.15, "stormy": 0.8}
    mod = weather_mod.get(weather, 1.0)

    items = []
    for item in FORAGE_ITEMS:
        if season not in item["seasons"]:
            continue
        if random.random() < item["prob"] * mod:
            items.append({"id": item["id"], "name": item["name"], "value": item["value"]})

    # 随机遇动物
    animal_encounter = None
    if random.random() < 0.15:
        if random.random() < 0.7:
            animal_encounter = random.choice(["野鸡","野兔","野山羊"])
        else:
            animal_encounter = random.choice(["狼","熊","虎"])

    return {"items": items, "animal": animal_encounter}


# ═══════════════════════════════════════════
# 鱼塘（简化版）
# ═══════════════════════════════════════════

@dataclass
class FishPond:
    level: int = 1
    capacity: int = 5
    fish: list[str] = field(default_factory=list)  # fish_ids
    water_quality: int = 80     # 0-100
    product_timer: int = 3

    def to_dict(self) -> dict:
        return {
            "level": self.level, "capacity": self.capacity,
            "fish": self.fish, "water_quality": self.water_quality,
            "product_timer": self.product_timer,
        }

    @classmethod
    def from_dict(cls, data: dict) -> FishPond:
        return cls(
            level=data.get("level", 1),
            capacity=data.get("capacity", 5),
            fish=data.get("fish", []),
            water_quality=data.get("water_quality", 80),
            product_timer=data.get("product_timer", 3),
        )
