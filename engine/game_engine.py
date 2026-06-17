"""
墨乡 (Mo Village) — 游戏引擎核心 v0.1
纯 Python，无外部依赖。管理所有游戏状态和逻辑。
"""
from __future__ import annotations
import json, random, enum, copy
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from .mine import MineState, MINE_STAMINA_COST, ATTACK_STAMINA_COST, mine_action, combat_action, random_enemy, descend, get_region, BOSSES, random_ore
from .fishing import FISHING_SPOTS, FISHING_STAMINA_COST, fish_action, available_fish, FISH
from .animals import Barn, ANIMALS, ANIMALS_BY_ID, FEED_TYPES, build_barn, buy_animal, feed_animals, pet_animals, graze_animals, collect_products, daily_animal_update
from .crafting import RECIPES, RECIPES_BY_ID, cook, MACHINES, SeedGene, breed_seeds, FORAGE_ITEMS, forage, FishPond


# ═══════════════════════════════════════════
# 常量
# ═══════════════════════════════════════════

class Season(enum.StrEnum):
    SPRING = "spring"
    SUMMER = "summer"
    AUTUMN = "autumn"
    WINTER = "winter"

SEASON_ORDER = [Season.SPRING, Season.SUMMER, Season.AUTUMN, Season.WINTER]
SEASON_NAMES = {Season.SPRING: "春", Season.SUMMER: "夏", Season.AUTUMN: "秋", Season.WINTER: "冬"}
DAYS_PER_SEASON = 28
HOURS_PER_DAY = 20  # 6:00 ~ 26:00 (凌晨2点)
DAY_START = 6
BEDTIME = 26

class Weather(enum.StrEnum):
    SUNNY = "sunny"
    RAINY = "rainy"
    STORMY = "stormy"

WEATHER_NAMES = {Weather.SUNNY: "晴", Weather.RAINY: "雨", Weather.STORMY: "暴风雨"}

class PlotState(enum.StrEnum):
    WASTELAND = "wasteland"
    TILLED = "tilled"
    PLANTED = "planted"
    GROWING = "growing"
    HARVESTABLE = "harvestable"

# 作物定义 (ID, 名称, 季节, 生长天数, 售价, 可反复收, 需深灌)
CROP_DEFS = [
    ("cabbage",   "青菜", [Season.SPRING], 3,  35, False, False),
    ("radish",    "萝卜", [Season.SPRING], 4,  55, False, False),
    ("potato",    "土豆", [Season.SPRING], 5,  80, False, False),
    ("tea",       "茶苗", [Season.SPRING], 8, 160, True,  False),
    ("sesame",    "芝麻", [Season.SUMMER], 4,  45, False, False),
    ("watermelon","西瓜", [Season.SUMMER], 6, 130, False, False),
    ("rice",      "稻谷", [Season.SUMMER], 7,  75, False, False),
    ("lotus_root","莲藕", [Season.SUMMER], 8, 170, False, True),
    ("sweet_potato","红薯",[Season.AUTUMN],5,  95, False, False),
    ("pumpkin",   "南瓜", [Season.AUTUMN], 7, 180, False, False),
]
CROPS_BY_ID = {c[0]: c for c in CROP_DEFS}
CROPS_BY_SEASON = {}
for c in CROP_DEFS:
    for s in c[2]:
        CROPS_BY_SEASON.setdefault(s, []).append(c)

STAMINA_COSTS = {"till": 3, "water": 2, "plant": 3, "deep_water": 3}
STAMINA_RESTORE = 100  # 睡觉恢复
INITIAL_MONEY = 500
INITIAL_STAMINA = 100
FARM_SIZE = 36  # 6x6


# ═══════════════════════════════════════════
# 数据类型
# ═══════════════════════════════════════════

@dataclass
class Plot:
    id: int
    state: PlotState = PlotState.WASTELAND
    crop_id: str = ""
    growth_progress: int = 0  # 已生长的天数
    watered: bool = False
    infested: bool = False
    weedy: bool = False
    
    def to_dict(self) -> dict:
        return {
            "id": self.id, "state": self.state.value,
            "crop_id": self.crop_id, "growth": self.growth_progress,
            "watered": self.watered, "infested": self.infested, "weedy": self.weedy,
        }

@dataclass
class Player:
    name: str = "农夫"
    money: int = INITIAL_MONEY
    stamina: int = INITIAL_STAMINA
    max_stamina: int = INITIAL_STAMINA
    hp: int = 100
    max_hp: int = 100
    farming_level: int = 1
    farming_exp: int = 0
    location: str = "farm"
    
    def to_dict(self) -> dict:
        return {
            "name": self.name, "money": self.money,
            "stamina": self.stamina, "max_stamina": self.max_stamina,
            "hp": self.hp, "max_hp": self.max_hp,
            "farming_level": self.farming_level, "farming_exp": self.farming_exp,
            "location": self.location,
        }

@dataclass
class GameState:
    """完整游戏状态"""
    year: int = 1
    season: Season = Season.SPRING
    day: int = 1
    hour: int = 6  # 6-26
    weather: Weather = Weather.SUNNY
    tomorrow_weather: Weather = Weather.SUNNY
    player: Player = field(default_factory=Player)
    plots: list[Plot] = field(default_factory=list)
    inventory: dict[str, int] = field(default_factory=dict)  # item_id → 数量
    ai_farmer_enabled: bool = False
    ai_farmer_interval: int = 10  # 秒
    ai_api_key: str = ""          # DeepSeek API Key，跟存档走
    ai_thought: str = ""          # AI 农夫当前思考
    ai_location: str = "farm"     # AI 独立位置，与玩家分离
    action_log: list[str] = field(default_factory=list)
    total_actions: int = 0
    # -- 新系统 --
    mine: Optional[MineState] = None
    barns: list[Barn] = field(default_factory=list)
    fishpond: Optional[FishPond] = None
    seeds: list[SeedGene] = field(default_factory=list)
    active_buffs: dict[str, int] = field(default_factory=dict)
    cooking_bonus: dict[str, int] = field(default_factory=dict)
    
    def __post_init__(self):
        if not self.plots:
            self.plots = [Plot(id=i) for i in range(FARM_SIZE)]
        if not self.inventory:
            # 初始种子：各季节给一些
            self.inventory = {
                "cabbage": 5, "radish": 3, "potato": 3, "tea": 2,
                "sesame": 5, "watermelon": 3, "rice": 5, "lotus_root": 2,
                "sweet_potato": 5, "pumpkin": 3,
            }
    
    # ── 只读属性 ──
    @property
    def season_name(self) -> str: return SEASON_NAMES[self.season]
    
    @property
    def weather_name(self) -> str: return WEATHER_NAMES[self.weather]
    
    @property
    def days_left(self) -> int: return DAYS_PER_SEASON - self.day
    
    @property
    def is_past_bedtime(self) -> bool: return self.hour >= BEDTIME
    
    def __log(self, msg: str):
        self.action_log.append(f"[{self.hour}:00] {msg}")
        if len(self.action_log) > 100:
            self.action_log = self.action_log[-50]
    
    # ── 农场数据 ──
    def farm_summary(self) -> dict:
        wasteland = tilled = planted = unwatered = harvestable = infested = weedy = 0
        for p in self.plots:
            s = p.state
            if s == PlotState.WASTELAND: wasteland += 1
            elif s == PlotState.TILLED: tilled += 1
            elif s in (PlotState.PLANTED, PlotState.GROWING):
                planted += 1
                if not p.watered: unwatered += 1
                if p.infested: infested += 1
                if p.weedy: weedy += 1
            elif s == PlotState.HARVESTABLE:
                planted += 1; harvestable += 1
                if not p.watered: unwatered += 1
        return {
            "total": len(self.plots), "wasteland": wasteland,
            "tilled": tilled, "planted": planted,
            "unwatered": unwatered, "harvestable": harvestable,
            "infested": infested, "weedy": weedy,
        }
    
    # ── 时间推进 ──
    def advance_time(self, hours: int = 1) -> str:
        """推进时间，返回状态消息"""
        self.hour += hours
        if self.hour >= BEDTIME:
            return "已经凌晨2点了，必须休息。"
        return ""
    
    def rest(self) -> str:
        """睡觉到第二天"""
        old_day = self.day
        self.hour = DAY_START
        self.day += 1
        if self.day > DAYS_PER_SEASON:
            self.day = 1
            idx = SEASON_ORDER.index(self.season)
            self.season = SEASON_ORDER[(idx + 1) % 4]
            if idx == 3:  # winter → spring
                self.year += 1
            # 换季：清除不适合当季的作物
            self._season_cleanup()
        
        self.player.stamina = min(self.player.stamina + STAMINA_RESTORE, self.player.max_stamina)
        
        # 每日结算：作物生长、虫害杂草随机
        self._daily_update()
        
        # 天气预报
        self._roll_weather()
        
        self.__log(f"💤 睡到第{self.day}天 {self.season_name} {self.weather_name}")
        return f"新的一天！第{self.year}年{self.season_name}季第{self.day}天 {self.weather_name}"
    
    def _daily_update(self):
        """每日结算：作物生长、虫害、杂草"""
        for p in self.plots:
            if p.state in (PlotState.PLANTED, PlotState.GROWING):
                # 浇水才生长
                if p.watered:
                    p.growth_progress += 1
                    crop = CROPS_BY_ID.get(p.crop_id)
                    if crop:
                        growth_days = crop[3]
                        if p.growth_progress >= growth_days:
                            if crop[5]:  # regrowth
                                p.state = PlotState.HARVESTABLE
                                p.growth_progress = 0  # reset for next regrowth
                            else:
                                p.state = PlotState.HARVESTABLE
                        else:
                            p.state = PlotState.GROWING
                
                # 随机虫害/杂草 (5%概率)
                if random.random() < 0.05:
                    p.infested = True
                if random.random() < 0.05:
                    p.weedy = True
            
            # 重置浇水状态
            p.watered = False
    
    def _season_cleanup(self):
        """换季清理：非当季作物枯萎"""
        for p in self.plots:
            if p.state in (PlotState.PLANTED, PlotState.GROWING, PlotState.HARVESTABLE):
                crop = CROPS_BY_ID.get(p.crop_id)
                if crop and self.season not in crop[2]:
                    p.state = PlotState.WASTELAND
                    p.crop_id = ""
                    p.growth_progress = 0
                    p.infested = False
                    p.weedy = False
    
    def _roll_weather(self):
        """天气预报"""
        r = random.random()
        if r < 0.3:
            self.weather = Weather.RAINY
        elif r < 0.35:
            self.weather = Weather.STORMY
        else:
            self.weather = Weather.SUNNY
    
    # ── 消耗体力 ──
    def _consume_stamina(self, amount: int) -> bool:
        if self.player.stamina < amount:
            return False
        self.player.stamina -= amount
        # 农耕经验
        self.player.farming_exp += amount
        if self.player.farming_exp >= self.player.farming_level * 20:
            self.player.farming_level += 1
            self.player.farming_exp = 0
            self.__log(f"🎉 农耕提升到{self.player.farming_level}级！")
        return True
    
    # ═══════════════════════════════════════
    # 农场操作
    # ═══════════════════════════════════════
    
    def water_all(self) -> str:
        """浇所有未浇水作物"""
        if self.player.location != "farm":
            self.player.location = "farm"
            return "回到农场"
        
        plots = [p for p in self.plots if p.state in (PlotState.PLANTED, PlotState.GROWING) and not p.watered]
        if not plots:
            return "没有需要浇水的地块"
        
        watered = 0
        for p in plots:
            cost = STAMINA_COSTS["deep_water"] if CROPS_BY_ID.get(p.crop_id, [None]*7)[6] else STAMINA_COSTS["water"]
            if not self._consume_stamina(cost):
                break
            p.watered = True
            watered += 1
        
        self.total_actions += 1
        return f"浇了{watered}块地" if watered else "体力不足"
    
    def till_all(self) -> str:
        """开垦所有荒地"""
        if self.player.location != "farm":
            self.player.location = "farm"
            return "回到农场"
        
        plots = [p for p in self.plots if p.state == PlotState.WASTELAND]
        if not plots:
            return "没有荒地了"
        
        tilled = 0
        for p in plots:
            if not self._consume_stamina(STAMINA_COSTS["till"]):
                break
            p.state = PlotState.TILLED
            tilled += 1
        
        self.total_actions += 1
        return f"开垦了{tilled}块荒地" if tilled else "体力不足"
    
    def harvest_all(self) -> str:
        """收获所有成熟作物（存入背包，而非自动售卖）"""
        if self.player.location != "farm":
            self.player.location = "farm"
            return "回到农场"
        
        plots = [p for p in self.plots if p.state == PlotState.HARVESTABLE]
        if not plots:
            return "没有可收的作物"
        
        harvested = 0
        for p in plots:
            crop = CROPS_BY_ID.get(p.crop_id)
            if crop:
                # 存入背包
                self.inventory[crop[0]] = self.inventory.get(crop[0], 0) + 1
            
            if crop and crop[5]:  # regrowth — reset to growing
                p.state = PlotState.GROWING
                p.growth_progress = 0
            else:
                p.state = PlotState.TILLED
                p.crop_id = ""
                p.growth_progress = 0
            p.infested = False
            p.weedy = False
            harvested += 1
        
        self.total_actions += 1
        return f"收获了{harvested}个作物，已放入背包"
    
    def plant_any(self) -> str:
        """自动选当季种子种植（消耗背包里的种子）"""
        if self.player.location != "farm":
            self.player.location = "farm"
            return "回到农场"
        
        season_crops = CROPS_BY_SEASON.get(self.season, [])
        if not season_crops:
            return f"{self.season_name}季没有可种的作物"
        
        # 找背包里有种子的当季作物
        available = [(c, self.inventory.get(c[0], 0)) for c in season_crops]
        available = [(c, n) for c, n in available if n > 0]
        if not available:
            return "背包里没有当季种子，去商店买吧"
        
        plots = [p for p in self.plots if p.state == PlotState.TILLED]
        if not plots:
            return "没有可种植的空地"
        
        planted = 0
        crop_idx = 0
        for p in plots:
            if not self._consume_stamina(STAMINA_COSTS["plant"]):
                break
            # 轮换种子
            crop, count = available[crop_idx % len(available)]
            if self.inventory.get(crop[0], 0) <= 0:
                crop_idx += 1
                if crop_idx >= len(available):
                    break
                crop, count = available[crop_idx % len(available)]
            p.state = PlotState.PLANTED
            p.crop_id = crop[0]
            p.growth_progress = 0
            p.watered = True  # 种植时自动浇水
            self.inventory[crop[0]] = self.inventory.get(crop[0], 0) - 1
            planted += 1
            crop_idx += 1
        
        self.total_actions += 1
        return f"种了{planted}棵作物" if planted else "体力不足"
    
    def cure_all(self) -> str:
        """除虫"""
        if self.player.location != "farm":
            self.player.location = "farm"
            return "回到农场"
        
        cured = 0
        for p in self.plots:
            if p.infested:
                p.infested = False
                cured += 1
        
        self.total_actions += 1
        return f"清除了{cured}块地的虫害" if cured else "没有虫害"
    
    def weed_all(self) -> str:
        """除草"""
        if self.player.location != "farm":
            self.player.location = "farm"
            return "回到农场"
        
        weeded = 0
        for p in self.plots:
            if p.weedy:
                p.weedy = False
                weeded += 1
        
        self.total_actions += 1
        return f"拔除了{weeded}块地的杂草" if weeded else "没有杂草"
    
    def navigate(self, location: str) -> str:
        """前往指定地点"""
        VALID = {"farm": "农场", "mine": "矿洞", "fishing": "钓鱼", "shop": "商店", "home": "家园", "forage": "采集地"}
        if location not in VALID:
            return f"未知地点: {location}"
        self.player.location = location
        self.total_actions += 1
        return f"前往{VALID[location]}"

    def sell(self, item_id: str, amount: int = 1) -> str:
        """出售背包物品"""
        crop = CROPS_BY_ID.get(item_id)
        if not crop:
            return f"未知物品: {item_id}"
        have = self.inventory.get(item_id, 0)
        amount = min(amount, have)
        if amount <= 0:
            return f"背包里没有{crop[1]}"
        self.inventory[item_id] = have - amount
        earnings = crop[4] * amount
        self.player.money += earnings
        self.total_actions += 1
        return f"卖了{amount}个{crop[1]}，获得{earnings}文"

    def buy_seeds(self, crop_id: str, amount: int = 1) -> str:
        """购买种子（必须在商店）"""
        if self.player.location != "shop":
            return "不在商店，无法购买"
        crop = CROPS_BY_ID.get(crop_id)
        if not crop:
            return f"未知种子: {crop_id}"
        if self.season not in crop[2]:
            return f"{crop[1]}不是当季作物"
        cost = crop[4] * amount  # 种子价格 = 售价
        if self.player.money < cost:
            return f"钱不够，需要{cost}文，只有{self.player.money}文"
        self.player.money -= cost
        self.inventory[crop_id] = self.inventory.get(crop_id, 0) + amount
        self.total_actions += 1
        return f"买了{amount}个{crop[1]}种子，花了{cost}文"

    # ═══════════════════════════════════════
    # 矿洞操作
    # ═══════════════════════════════════════

    def mine_init(self) -> str:
        if not self.mine:
            self.mine = MineState()
            self.mine.generate_floor()
            return "进入矿洞"
        return "已在矿洞中"

    def mine_dig(self) -> str:
        if self.player.location != "mine":
            return "不在矿洞"
        if not self.mine:
            self.mine = MineState()
        result = mine_action(self.player.stamina, self.mine.current_floor)
        if "error" in result:
            return result["error"]
        self.player.stamina -= result["stamina_cost"]
        if result["found"]:
            self.inventory[result["found"]] = self.inventory.get(result["found"], 0) + 1
            return f"挖到了{result['name']}！价值{result['value']}文"
        return f"挖到了{result['name']}，不值钱"

    def mine_fight(self) -> str:
        if self.player.location != "mine":
            return "不在矿洞"
        if not self.mine:
            self.mine = MineState()
        if self.mine.current_floor in BOSSES:
            enemy = BOSSES[self.mine.current_floor]
        else:
            enemy = random_enemy(self.mine.current_floor)
        if not enemy:
            return "没有敌人"
        if self.player.stamina < ATTACK_STAMINA_COST:
            return "体力不足，无法战斗"
        self.player.stamina -= ATTACK_STAMINA_COST
        # 攻击力 = 基础 + 农耕等级加成
        atk = 5 + self.player.farming_level
        result = combat_action(self.player.hp, atk, enemy)
        self.player.hp = max(0, self.player.hp - result["hp_lost"])
        if result["win"]:
            self.player.money += result["gold"]
            for drop in result["drops"]:
                self.inventory[drop] = self.inventory.get(drop, 0) + 1
            self.mine.enemies_defeated[enemy.id] = self.mine.enemies_defeated.get(enemy.id, 0) + 1
            return f"击败了{enemy.name}！获得{result['gold']}文 + {len(result['drops'])}个掉落"
        return f"被{enemy.name}打败了，损失{result['hp_lost']}HP"

    def mine_descend(self) -> str:
        if self.player.location != "mine":
            return "不在矿洞"
        if not self.mine:
            self.mine = MineState()
        boss_defeated = {str(k): True for k in BOSSES if self.mine.enemies_defeated.get(BOSSES[k].id, 0) > 0}
        result = descend(self.mine.current_floor, self.mine.max_floor, boss_defeated)
        if "error" in result:
            return result["error"]
        self.mine.current_floor = result["new_floor"]
        self.mine.max_floor = result["max_floor"]
        self.mine.floor_cleared = False
        self.mine.player_x = 3
        self.mine.player_y = 0
        self.mine.generate_floor()
        _, _, name, icon = result["region"]
        return f"下到第{self.mine.current_floor}层 {icon}{name}"

    # ═══════════════════════════════════════
    # 钓鱼操作
    # ═══════════════════════════════════════

    def fish(self, spot_id: str = "") -> str:
        valid_spots = {"creek", "pond", "river", "mine_water", "waterfall"}
        if spot_id not in valid_spots:
            spot_id = "creek"
        result = fish_action(spot_id, self.season.value, self.weather.value, self.hour, self.player.stamina)
        if "error" in result:
            return result["error"]
        self.player.stamina -= result["stamina_cost"]
        if result.get("fish_id"):
            self.inventory[result["fish_id"]] = self.inventory.get(result["fish_id"], 0) + 1
            diff_stars = "★" * result["difficulty"]
            return f"钓到了{result['name']}！{diff_stars} 价值{result['value']}文"
        return "鱼跑了..."

    # ═══════════════════════════════════════
    # 畜牧操作
    # ═══════════════════════════════════════

    def animal_build_barn(self, barn_type: str) -> str:
        if self.player.location != "home":
            return "请先回家"
        result = build_barn(barn_type, self.player.money, self.inventory)
        if "error" in result:
            return result["error"]
        self.player.money -= result["money_cost"]
        self.barns.append(Barn(barn_type=barn_type))
        return f"建造了{result['name']}！"

    def animal_buy(self, barn_idx: int, animal_id: str) -> str:
        if self.player.location != "home":
            return "请先回家"
        if barn_idx < 0 or barn_idx >= len(self.barns):
            return "畜舍不存在"
        barn = self.barns[barn_idx]
        result = buy_animal(barn, animal_id, self.player.money)
        if "error" in result:
            return result["error"]
        self.player.money -= result["money_cost"]
        return f"购买了{result['bought']}！畜舍{result['total_animals']}/{barn.capacity}"

    def animal_feed(self, barn_idx: int, feed_type: str = "hay") -> str:
        if barn_idx < 0 or barn_idx >= len(self.barns):
            return "畜舍不存在"
        result = feed_animals(self.barns[barn_idx], feed_type, self.inventory)
        if "error" in result:
            return result["error"]
        return f"喂了{result['fed']}只动物 ({result['feed_used']})"

    def animal_pet(self, barn_idx: int) -> str:
        if barn_idx < 0 or barn_idx >= len(self.barns):
            return "畜舍不存在"
        result = pet_animals(self.barns[barn_idx])
        return f"抚摸{result['petted']}只动物，心情上升"

    def animal_collect(self, barn_idx: int) -> str:
        if barn_idx < 0 or barn_idx >= len(self.barns):
            return "畜舍不存在"
        result = collect_products(self.barns[barn_idx], self.inventory)
        if result.get("message"):
            return result["message"]
        items = ", ".join(f"{k}x{v}" for k, v in result["collected"].items())
        return f"收集了: {items}"

    # ═══════════════════════════════════════
    # 烹饪
    # ═══════════════════════════════════════

    def cook_recipe(self, recipe_id: str) -> str:
        result = cook(recipe_id, self.inventory)
        if "error" in result:
            return result["error"]
        self.player.stamina = min(self.player.max_stamina, self.player.stamina + result["stamina_restore"])
        self.player.hp = min(self.player.max_hp, self.player.hp + result["hp_restore"])
        if result["buff_type"]:
            self.cooking_bonus[result["buff_type"]] = result["buff_value"]
        return f"烹饪了{result['cooked']}！恢复{result['stamina_restore']}体力"

    # ═══════════════════════════════════════
    # 采集
    # ═══════════════════════════════════════

    def forage_action(self) -> str:
        if self.player.location != "forage":
            self.player.location = "forage"
        result = forage(self.season.value, self.weather.value)
        count = 0
        for item in result["items"]:
            self.inventory[item["id"]] = self.inventory.get(item["id"], 0) + 1
            count += 1
        msg = f"采集到{count}样物品"
        if result["animal"]:
            msg += f"，遇到了{result['animal']}！"
        return msg

    # ═══════════════════════════════════════
    # 序列化
    # ═══════════════════════════════════════
    
    def to_dict(self) -> dict:
        return {
            "year": self.year, "season": self.season.value,
            "day": self.day, "hour": self.hour,
            "weather": self.weather.value,
            "tomorrow_weather": self.tomorrow_weather.value,
            "player": self.player.to_dict(),
            "plots": [p.to_dict() for p in self.plots],
            "inventory": self.inventory,
            "ai_farmer_enabled": self.ai_farmer_enabled,
            "ai_farmer_interval": self.ai_farmer_interval,
            "ai_api_key": self.ai_api_key,
            "ai_thought": self.ai_thought,
            "ai_location": self.ai_location,
            "total_actions": self.total_actions,
            "mine": self.mine.to_dict() if self.mine else None,
            "barns": [b.to_dict() for b in self.barns],
            "fishpond": self.fishpond.to_dict() if self.fishpond else None,
            "seeds": [s.to_dict() for s in self.seeds],
            "cooking_bonus": self.cooking_bonus,
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> GameState:
        gs = cls(
            year=data.get("year", 1),
            season=Season(data.get("season", "spring")),
            day=data.get("day", 1),
            hour=data.get("hour", 6),
            weather=Weather(data.get("weather", "sunny")),
            tomorrow_weather=Weather(data.get("tomorrow_weather", "sunny")),
            ai_farmer_enabled=data.get("ai_farmer_enabled", False),
            ai_farmer_interval=data.get("ai_farmer_interval", 10),
            ai_api_key=data.get("ai_api_key", ""),
            ai_thought=data.get("ai_thought", ""),
            ai_location=data.get("ai_location", "farm"),
            total_actions=data.get("total_actions", 0),
        )
        pdata = data.get("player", {})
        gs.player = Player(
            name=pdata.get("name", "农夫"),
            money=pdata.get("money", INITIAL_MONEY),
            stamina=pdata.get("stamina", INITIAL_STAMINA),
            max_stamina=pdata.get("max_stamina", INITIAL_STAMINA),
            hp=pdata.get("hp", 100),
            max_hp=pdata.get("max_hp", 100),
            farming_level=pdata.get("farming_level", 1),
            farming_exp=pdata.get("farming_exp", 0),
            location=pdata.get("location", "farm"),
        )
        gs.plots = []
        for pd in data.get("plots", []):
            p = Plot(
                id=pd["id"],
                state=PlotState(pd.get("state", "wasteland")),
                crop_id=pd.get("crop_id", ""),
                growth_progress=pd.get("growth", 0),
                watered=pd.get("watered", False),
                infested=pd.get("infested", False),
                weedy=pd.get("weedy", False),
            )
            gs.plots.append(p)
        while len(gs.plots) < FARM_SIZE:
            gs.plots.append(Plot(id=len(gs.plots)))
        gs.inventory = data.get("inventory", {})
        gs.cooking_bonus = data.get("cooking_bonus", {})
        if data.get("mine"):
            gs.mine = MineState.from_dict(data["mine"])
        gs.barns = [Barn.from_dict(b) for b in data.get("barns", [])]
        if data.get("fishpond"):
            gs.fishpond = FishPond.from_dict(data["fishpond"])
        gs.seeds = [SeedGene(**s) for s in data.get("seeds", [])]
        return gs
    
    def summary(self) -> str:
        """一行摘要"""
        farm = self.farm_summary()
        return (
            f"第{self.year}年{self.season_name}季第{self.day}天 {self.hour}:00 {self.weather_name} "
            f"💰{self.player.money} ⚡{self.player.stamina}/{self.player.max_stamina} "
            f"📍{self.player.location} "
            f"🌾{farm['planted']}/{farm['total']} 💧{farm['unwatered']} 🌽{farm['harvestable']}"
        )
