"""
墨乡 — AI 农夫 (DeepSeek Function Calling)
服务端原生运行，不依赖浏览器。每个 tick 调用 DeepSeek 做智能决策。
"""
import json, time
import httpx

DEEPSEEK_API = "https://api.deepseek.com/v1/chat/completions"
MODEL = "deepseek-v4-pro"

# ═══════════════════════════════════════════
# 系统提示词
# ═══════════════════════════════════════════

SYSTEM_PROMPT = """你是「墨乡」游戏里的 AI 农夫。你拥有一片 6×6 共 36 块田地。你需要管理农场：种地、浇水、收获、除虫、除草，也可以去钓鱼、挖矿。

## 核心规则
- 一年 4 季：春→夏→秋→冬，每季 28 天
- 每天 6:00~26:00(凌晨2点)，26:00 强制睡觉
- 体力 0~100，开垦耗 3，浇水耗 2(深灌3)，种植耗 3
- 体力 < 30 时必须睡觉恢复
- 只有浇过水的作物才会在过夜时生长
- 虫害/杂草每天 5% 概率出现，不处理会导致减产
- 雨天自动浇水，暴风雨天不适合劳作

## 当季作物
- 春：青菜(3天/35文)、萝卜(4天/55文)、土豆(5天/80文)、茶苗(8天/160文，可反复收)
- 夏：芝麻(4天/45文)、西瓜(6天/130文)、稻谷(7天/75文)、莲藕(8天/170文，需深灌)
- 秋：红薯(5天/95文)、南瓜(7天/180文)
- 冬：无作物可种，去钓鱼或挖矿

## 其他地点
- 矿洞：挖矿赚钱，雨天/冬天无事做时去
- 钓鱼：随时可去
- 商店：买种子，必须在这里才能买
- 家园：休息

## 决策优先级
1. 不在农场？农场有活 → 回农场
2. 农场有活但没种子，且有钱 → 去商店买种子
3. 体力 < 30 → 睡觉
4. 有虫害 → 除虫
5. 有杂草 → 除草
6. 有成熟作物 → 收获
7. 有未浇水作物 → 浇水
8. 有荒地 → 开垦
9. 有已开垦空地且有当季种子 → 种植
10. 无事可做且体力 > 50 → 去钓鱼或挖矿（雨天/冬天优先矿洞）
11. 否则 → 睡觉

## 重要
- 你身在何处做什么，必须从 state 里的 player.location 判断
- 每次只选一个最优先的行动
- 不要反复执行同一操作（比如无限浇水）
- 背包里没种子时要去商店买，买完回农场种
- 如果之前操作失败（比如种不了），换一个行动而不是重试相同操作"""


# ═══════════════════════════════════════════
# Function Calling 工具定义
# ═══════════════════════════════════════════

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "water_all",
            "description": "浇灌所有未浇水的作物。雨天不需要浇水。",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "till_all",
            "description": "开垦所有荒地，使其变为可种植的耕地。",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "harvest_all",
            "description": "收获所有成熟的作物并赚钱。",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "plant_any",
            "description": "在所有已开垦的空地上随机种植当季作物。确认当前季节有种可种。",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "cure_all",
            "description": "清除所有地块的虫害。",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "weed_all",
            "description": "拔除所有地块的杂草。",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "rest",
            "description": "睡觉到第二天早上 6:00。恢复体力，作物生长，季节可能推进。体力不足时必须使用。",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "buy_seeds",
            "description": "在商店购买当季种子。必须在商店(shop)位置。参数crop_id为作物ID（如cabbage, radish, potato, tea, sesame, watermelon, rice, lotus_root, sweet_potato, pumpkin）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "crop_id": {
                        "type": "string",
                        "description": "要购买的种子ID，必须是当季作物"
                    }
                },
                "required": ["crop_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "sell",
            "description": "出售背包里的作物换钱。",
            "parameters": {
                "type": "object",
                "properties": {
                    "item_id": {
                        "type": "string",
                        "description": "要出售的物品ID"
                    }
                },
                "required": ["item_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "navigate",
            "description": "前往指定地点。",
            "parameters": {
                "type": "object",
                "properties": {
                    "location": {
                        "type": "string",
                        "enum": ["farm", "mine", "fishing", "shop", "home"],
                        "description": "目标地点"
                    }
                },
                "required": ["location"]
            }
        }
    },
]


def build_user_message(gs, last_result: str = "") -> str:
    """从 GameState 构建给 AI 的状态描述"""
    farm = gs.farm_summary()
    p = gs.player
    # 背包摘要
    inv = gs.inventory or {}
    inv_items = [(k, v) for k, v in inv.items() if v > 0]
    inv_str = "、".join(f"{k}x{v}" for k, v in inv_items) if inv_items else "空"
    # 上次操作结果
    feedback = f"\n上次操作结果：{last_result}" if last_result else ""
    return f"""当前状态：
时间：第{gs.year}年{gs.season_name}季 第{gs.day}天 {gs.hour}:00
天气：{gs.weather_name}
位置：{p.location}
体力：{p.stamina}/{p.max_stamina}
金钱：{p.money}文
农耕等级：{p.farming_level}
背包：{inv_str}{feedback}

农场（共{farm['total']}块地）：
- 荒地：{farm['wasteland']}
- 已开垦空地：{farm['tilled']}
- 已种植：{farm['planted']}
- 未浇水：{farm['unwatered']}
- 可收获：{farm['harvestable']}
- 虫害：{farm['infested']}
- 杂草：{farm['weedy']}

请决定下一步行动。"""


def ai_decide(gs, api_key: str, last_result: str = "") -> dict:
    """
    调用 DeepSeek 做一次决策。
    返回 {"action": "water_all", "debug": {...}} 或 {"action": None, "debug": {...}}
    """
    result = {"action": None, "debug": {}}
    dbg = result["debug"]
    dbg["model"] = MODEL
    dbg["timestamp"] = time.strftime("%H:%M:%S")
    dbg["user_message"] = build_user_message(gs, last_result)

    if not api_key:
        dbg["error"] = "未配置 API Key"
        return result

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": dbg["user_message"]},
    ]
    dbg["system_prompt_len"] = len(SYSTEM_PROMPT)

    try:
        resp = httpx.post(
            DEEPSEEK_API,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": MODEL,
                "messages": messages,
                "tools": TOOLS,
                "tool_choice": "auto",
                "thinking": {"type": "disabled"},
                "temperature": 0.1,
                "max_tokens": 1000,
            },
            timeout=30.0,
        )
        dbg["http_status"] = resp.status_code
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        dbg["error"] = str(e)
        return result

    dbg["usage"] = data.get("usage", {})
    choice = data.get("choices", [{}])[0]
    dbg["finish_reason"] = choice.get("finish_reason", "")

    msg = choice.get("message", {})
    dbg["raw_content"] = msg.get("content", "")
    dbg["reasoning"] = msg.get("reasoning_content", "")

    # 优先使用 tool_calls
    tool_calls = msg.get("tool_calls")
    dbg["tool_calls"] = tool_calls
    dbg["parse_method"] = "tool_calls" if tool_calls else "content_fallback"

    if tool_calls:
        tc = tool_calls[0]
        func_name = tc["function"]["name"]
        func_args = json.loads(tc["function"].get("arguments", "{}"))
        dbg["func_name"] = func_name
        dbg["func_args"] = func_args
        if func_name == "navigate":
            loc = func_args.get("location", "farm")
            result["action"] = f"navigate:{loc}"
        elif func_name == "buy_seeds":
            crop = func_args.get("crop_id", "")
            result["action"] = f"buy_seeds:{crop}"
        elif func_name == "sell":
            item = func_args.get("item_id", "")
            result["action"] = f"sell:{item}"
        else:
            result["action"] = func_name
        return result

    # Fallback: 内容里找操作名
    content = msg.get("content", "") or msg.get("reasoning_content", "")
    if not content:
        dbg["warning"] = "模型未返回有效决策"
        return result

    valid_actions = ["water_all", "till_all", "harvest_all", "plant_any",
                     "cure_all", "weed_all", "rest", "navigate"]
    for action in valid_actions:
        if action in content:
            dbg["warning"] = "fallback 解析（非 tool_calls）"
            if action == "navigate":
                for loc in ["farm", "mine", "fishing", "shop", "home"]:
                    if loc in content and loc != "navigate":
                        result["action"] = f"navigate:{loc}"
                        return result
                result["action"] = "navigate:farm"
                return result
            result["action"] = action
            return result

    dbg["warning"] = f"无法从回复解析操作: {content[:200]}"
    return result


def ai_summary(gs, api_key: str) -> str:
    """让 AI 生成当前状态的一句话总结（用于前端展示）"""
    if not api_key:
        return ""

    messages = [
        {"role": "system", "content": "你是墨乡游戏里的AI农夫。用一句话（20字内）告诉玩家你当前在做什么。中文，口语化。"},
        {"role": "user", "content": build_user_message(gs)},
    ]

    try:
        resp = httpx.post(
            DEEPSEEK_API,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": MODEL,
                "messages": messages,
                "thinking": {"type": "disabled"},
                "max_tokens": 100,
            },
            timeout=15.0,
        )
        resp.raise_for_status()
        data = resp.json()
        content = data["choices"][0]["message"].get("content", "")
        return content.strip()
    except Exception as e:
        print(f"[AI农夫] 总结生成失败: {e}")
        return ""
