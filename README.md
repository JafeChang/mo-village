# 墨乡 · Mo Village

> 文字田园游戏 — Python + FastAPI 后端，纯 HTML/CSS/JS 前端，DeepSeek AI 农夫

墨乡是一个牧语风格的文字农耕游戏。你继承了一片 6×6 的荒废田地，四季轮转，种菜、钓鱼、挖矿、养畜、烹饪、育种——还有一个 AI 农夫替你打理农场。

## ✨ 特性

| 系统 | 说明 |
|------|------|
| 🌾 **农耕** | 36 块田地，开垦 / 浇水 / 种植 / 收获，当季作物 10 种 |
| ⛏️ **矿洞** | 百层矿洞，9 种矿石，敌人战斗 + BOSS 战 |
| 🎣 **钓鱼** | 6 个钓点，20+ 种鱼类 |
| 🐄 **畜牧** | 建造畜舍，养鸡 / 牛 / 羊，每天收集产品 |
| 🍳 **烹饪** | 20+ 道菜谱，恢复体力 + 增益 Buff |
| 🧬 **育种** | 种子杂交育种系统 |
| 🌿 **采集** | 季节限定野生物品，与小动物偶遇 |
| 🐟 **鱼塘** | 养鱼 + 繁殖 |
| 🤖 **AI 农夫** | DeepSeek v4-pro 驱动的自主管家，自动干农活 |

## 🚀 快速开始

### Docker

```bash
docker build -t mo-village .
docker run -d --name mo-village -p 8766:8766 mo-village
```

打开 `http://localhost:8766`

### 本地运行

```bash
pip install -r requirements.txt
python server/server.py
```

## 🏗️ 架构

```
mo-village/
├── engine/           # 纯 Python 游戏引擎
│   ├── game_engine.py   # 核心引擎：地块、天气、时间、玩家状态
│   ├── animals.py       # 畜牧系统
│   ├── mine.py          # 矿洞系统
│   ├── fishing.py       # 钓鱼系统
│   ├── crafting.py      # 烹饪 / 育种 / 采集 / 鱼塘
│   ├── save_manager.py  # SQLite 存档管理
│   └── ai_farmer.py     # AI 农夫 (DeepSeek Function Calling)
├── server/
│   └── server.py        # FastAPI + WebSocket 实时推送
├── web/
│   └── index.html       # 单页游戏界面 (移动端适配)
├── data/                # 存档数据 (不纳入版本控制)
├── Dockerfile
└── requirements.txt     # fastapi, uvicorn, httpx
```

- **后端**: FastAPI → REST API + WebSocket
- **前端**: 原生 JS 单页应用，480px 移动端适配
- **状态**: 服务端 GameState，WebSocket 实时同步
- **AI**: httpx 直调 DeepSeek API，Function Calling 决策

## 🔧 AI 农夫

在游戏内粘贴 DeepSeek API Key 即可启用。AI 农夫按 10 秒间隔自主决策：种地、浇水、收获、除虫、钓鱼、挖矿，有独立的行动位置，不会抢玩家的视角。

## 📄 协议

[MIT License](LICENSE)
