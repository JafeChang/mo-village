"""
墨乡 — API 服务器 (FastAPI)
REST 接口 + WebSocket 状态推送 + AI 农夫
"""
import os, sys, json, asyncio, threading, time
from datetime import datetime
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from engine.game_engine import GameState, CROPS_BY_ID, CROPS_BY_SEASON, FARM_SIZE, SEASON_NAMES
from engine.save_manager import list_saves, create_save, load_save, save_save, delete_save, rename_save
from engine.ai_farmer import ai_decide, ai_summary

app = FastAPI(title="墨乡 Mo Village API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# WebSocket 连接管理
ws_connections: dict[str, list[WebSocket]] = {}  # save_id → [ws, ...]
ai_threads: dict[str, threading.Thread] = {}
ai_stop_flags: dict[str, bool] = {}


# ═══════════════════════════════════════════
# 存档 CRUD
# ═══════════════════════════════════════════

class CreateSaveRequest(BaseModel):
    name: str = "新存档"
    ai_api_key: str = ""

class ActionRequest(BaseModel):
    action: str
    target: str = ""

class SetAIKeyRequest(BaseModel):
    ai_api_key: str

@app.get("/api/health")
async def health():
    return {"status": "ok", "game": "墨乡 Mo Village", "version": "0.1.0"}

@app.get("/api/saves")
async def api_list_saves():
    saves = list_saves()
    # 用实际线程状态覆盖 DB 里的标记
    for s in saves:
        tid = s["id"]
        if tid in ai_threads and ai_threads[tid].is_alive():
            s["ai_running"] = True
        else:
            s["ai_running"] = False
    return saves

@app.post("/api/saves")
async def api_create_save(req: CreateSaveRequest):
    save_id = create_save(req.name, req.ai_api_key)
    return {"save_id": save_id}

@app.get("/api/saves/{save_id}")
async def api_load_save(save_id: str):
    gs = load_save(save_id)
    if not gs:
        raise HTTPException(404, "存档不存在")
    return {"save_id": save_id, "state": gs.to_dict(), "summary": gs.summary(), "has_ai_key": bool(gs.ai_api_key)}

@app.delete("/api/saves/{save_id}")
async def api_delete_save(save_id: str):
    # 停止 AI 农夫线程
    ai_stop_flags[save_id] = True
    ai_threads.pop(save_id, None)
    ai_stop_flags.pop(save_id, None)
    ws_connections.pop(save_id, None)
    delete_save(save_id)
    return {"ok": True}

@app.patch("/api/saves/{save_id}/name")
async def api_rename_save(save_id: str, name: str):
    rename_save(save_id, name)
    return {"ok": True}


@app.patch("/api/saves/{save_id}/ai-key")
async def api_set_ai_key(save_id: str, req: SetAIKeyRequest):
    gs = load_save(save_id)
    if not gs:
        raise HTTPException(404, "存档不存在")
    gs.ai_api_key = req.ai_api_key
    save_save(save_id, gs)
    return {"ok": True}


# ═══════════════════════════════════════════
# 游戏操作
# ═══════════════════════════════════════════

@app.post("/api/saves/{save_id}/action")
async def api_action(save_id: str, req: ActionRequest):
    gs = load_save(save_id)
    if not gs:
        raise HTTPException(404, "存档不存在")
    
    action = req.action
    result = ""
    
    if action == "water_all":
        result = gs.water_all()
    elif action == "till_all":
        result = gs.till_all()
    elif action == "harvest_all":
        result = gs.harvest_all()
    elif action == "plant_any":
        result = gs.plant_any()
    elif action == "cure_all":
        result = gs.cure_all()
    elif action == "weed_all":
        result = gs.weed_all()
    elif action == "rest":
        result = gs.rest()
    elif action == "navigate":
        result = gs.navigate(req.target)
    elif action == "sell":
        result = gs.sell(req.target, 1)
    elif action == "buy_seeds":
        result = gs.buy_seeds(req.target, 1)
    # -- 矿洞 --
    elif action == "mine_dig":
        result = gs.mine_dig()
    elif action == "mine_fight":
        result = gs.mine_fight()
    elif action == "mine_descend":
        result = gs.mine_descend()
    # -- 钓鱼 --
    elif action == "fish":
        result = gs.fish(req.target or "creek")
    # -- 畜牧 --
    elif action == "animal_build_barn":
        result = gs.animal_build_barn(req.target or "coop")
    elif action == "animal_buy":
        result = gs.animal_buy(0, req.target)
    elif action == "animal_feed":
        result = gs.animal_feed(0, req.target or "hay")
    elif action == "animal_pet":
        result = gs.animal_pet(0)
    elif action == "animal_collect":
        result = gs.animal_collect(0)
    # -- 烹饪 --
    elif action == "cook":
        result = gs.cook_recipe(req.target)
    # -- 采集 --
    elif action == "forage":
        result = gs.forage_action()
    else:
        raise HTTPException(400, f"未知操作: {action}")
    
    save_save(save_id, gs)
    
    # WebSocket 广播
    await broadcast_state(save_id, gs)
    
    return {"result": result, "state": gs.to_dict(), "summary": gs.summary()}


@app.post("/api/saves/{save_id}/ai-farmer/start")
async def api_start_ai(save_id: str):
    gs = load_save(save_id)
    if not gs:
        raise HTTPException(404, "存档不存在")
    
    gs.ai_farmer_enabled = True
    save_save(save_id, gs)
    
    if save_id in ai_threads and ai_threads[save_id].is_alive():
        return {"ok": True, "message": "AI 农夫已在运行"}
    
    ai_stop_flags[save_id] = False
    t = threading.Thread(target=ai_loop, args=(save_id,), daemon=True)
    t.start()
    ai_threads[save_id] = t
    
    return {"ok": True, "message": "AI 农夫已启动"}


@app.post("/api/saves/{save_id}/ai-farmer/stop")
async def api_stop_ai(save_id: str):
    gs = load_save(save_id)
    if gs:
        gs.ai_farmer_enabled = False
        save_save(save_id, gs)
    
    ai_stop_flags[save_id] = True
    return {"ok": True, "message": "AI 农夫已停止"}


# ═══════════════════════════════════════════
# WebSocket
# ═══════════════════════════════════════════

@app.websocket("/ws/{save_id}")
async def ws_game(websocket: WebSocket, save_id: str):
    await websocket.accept()
    ws_connections.setdefault(save_id, []).append(websocket)
    
    # 发送当前状态
    gs = load_save(save_id)
    if gs:
        await websocket.send_json({"type": "state", "data": gs.to_dict()})
    
    try:
        while True:
            msg = await websocket.receive_json()
            action_type = msg.get("type", "")
            
            if action_type == "action":
                action = msg.get("action", "")
                target = msg.get("target", "")
                gs = load_save(save_id)
                if not gs:
                    await websocket.send_json({"type": "error", "message": "存档不存在"})
                    continue
                
                result = ""
                if action == "water_all": result = gs.water_all()
                elif action == "till_all": result = gs.till_all()
                elif action == "harvest_all": result = gs.harvest_all()
                elif action == "plant_any": result = gs.plant_any()
                elif action == "cure_all": result = gs.cure_all()
                elif action == "weed_all": result = gs.weed_all()
                elif action == "rest": result = gs.rest()
                elif action == "navigate": result = gs.navigate(target)
                elif action == "sell": result = gs.sell(target, 1)
                elif action == "buy_seeds": result = gs.buy_seeds(target, 1)
                elif action == "mine_dig": result = gs.mine_dig()
                elif action == "mine_fight": result = gs.mine_fight()
                elif action == "mine_descend": result = gs.mine_descend()
                elif action == "fish": result = gs.fish(target or "creek")
                elif action == "animal_build_barn": result = gs.animal_build_barn(target or "coop")
                elif action == "animal_buy": result = gs.animal_buy(0, target)
                elif action == "animal_feed": result = gs.animal_feed(0, target or "hay")
                elif action == "animal_pet": result = gs.animal_pet(0)
                elif action == "animal_collect": result = gs.animal_collect(0)
                elif action == "cook": result = gs.cook_recipe(target)
                elif action == "forage": result = gs.forage_action()
                else:
                    await websocket.send_json({"type": "error", "message": f"未知操作: {action}"})
                    continue
                
                save_save(save_id, gs)
                await broadcast_state(save_id, gs)
                await websocket.send_json({"type": "result", "message": result})
            
            elif action_type == "ping":
                await websocket.send_json({"type": "pong"})
    
    except WebSocketDisconnect:
        pass
    finally:
        if save_id in ws_connections:
            ws_connections[save_id] = [w for w in ws_connections[save_id] if w != websocket]


async def broadcast_state(save_id: str, gs: GameState):
    """广播状态到所有连接的 WebSocket"""
    if save_id not in ws_connections:
        return
    dead = []
    for ws in ws_connections[save_id]:
        try:
            await ws.send_json({"type": "state", "data": gs.to_dict()})
        except:
            dead.append(ws)
    for ws in dead:
        ws_connections[save_id].remove(ws)


# ═══════════════════════════════════════════
# AI 农夫循环（DeepSeek 驱动）
# ═══════════════════════════════════════════

_event_loop = None

@app.on_event("startup")
async def startup():
    global _event_loop
    _event_loop = asyncio.get_running_loop()


def ai_loop(save_id: str):
    """AI 农夫后台循环 — DeepSeek 智能决策"""
    last_result = ""
    while not ai_stop_flags.get(save_id, True):
        try:
            gs = load_save(save_id)
            if not gs or not gs.ai_farmer_enabled:
                break

            api_key = gs.ai_api_key
            if not api_key:
                gs.ai_thought = "需要配置 AI Key"
                save_save(save_id, gs)
                _broadcast(save_id, gs)
                time.sleep(5)
                continue

            # 显示思考状态
            gs.ai_thought = "🤔 思考中..."
            save_save(save_id, gs)
            _broadcast(save_id, gs)

            # ── AI 独立视角：临时切换到 AI 的位置 ──
            player_loc = gs.player.location
            gs.player.location = gs.ai_location

            # 调用 DeepSeek 决策

            decision = ai_decide(gs, api_key, last_result)
            action = decision.get("action")

            # 广播 debug 信息
            _broadcast_debug(save_id, decision.get("debug", {}))

            if action is None:
                err = decision.get("debug", {}).get("error", "未知错误")
                gs.ai_thought = f"API 调用失败: {err}"
                gs.player.location = player_loc  # 还原玩家位置
                save_save(save_id, gs)
                _broadcast(save_id, gs)
                time.sleep(15)
                continue

            # 执行操作
            result = ""
            if action == "water_all":
                result = gs.water_all()
            elif action == "till_all":
                result = gs.till_all()
            elif action == "harvest_all":
                result = gs.harvest_all()
            elif action == "plant_any":
                result = gs.plant_any()
            elif action == "cure_all":
                result = gs.cure_all()
            elif action == "weed_all":
                result = gs.weed_all()
            elif action == "rest":
                result = gs.rest()
            elif action.startswith("navigate:"):
                loc = action.split(":", 1)[1]
                result = gs.navigate(loc)
            elif action == "mine_dig":
                result = gs.mine_dig()
            elif action == "mine_fight":
                result = gs.mine_fight()
            elif action == "mine_descend":
                result = gs.mine_descend()
            elif action == "fish":
                result = gs.fish("creek")
            elif action == "animal_feed":
                result = gs.animal_feed(0)
            elif action == "animal_pet":
                result = gs.animal_pet(0)
            elif action == "animal_collect":
                result = gs.animal_collect(0)
            elif action == "forage":
                result = gs.forage_action()
            elif action.startswith("buy_seeds:"):
                crop = action.split(":", 1)[1]
                result = gs.buy_seeds(crop, 1)
            elif action.startswith("sell:"):
                item = action.split(":", 1)[1]
                result = gs.sell(item, 1)
            else:
                result = f"未知决策: {action}"

            last_result = result

            # 生成一句话总结（在还原位置前，用 AI 视角）
            thought = ai_summary(gs, api_key) if api_key else ""
            gs.ai_thought = thought or f"执行了: {result}"

            # ── 还原玩家位置，更新 AI 位置 ──
            gs.ai_location = gs.player.location
            gs.player.location = player_loc

            save_save(save_id, gs)
            _broadcast(save_id, gs)

            # 每个操作后暂停
            time.sleep(gs.ai_farmer_interval)

        except Exception as e:
            print(f"[AI农夫 {save_id}] 错误: {e}")
            time.sleep(10)

    print(f"[AI农夫 {save_id}] 已停止")


def _broadcast(save_id: str, gs: GameState):
    """从线程安全地广播状态到 WebSocket"""
    if _event_loop and _event_loop.is_running():
        asyncio.run_coroutine_threadsafe(broadcast_state(save_id, gs), _event_loop)


def _broadcast_debug(save_id: str, debug: dict):
    """从线程安全地广播 AI debug 信息到 WebSocket"""
    if _event_loop and _event_loop.is_running():
        asyncio.run_coroutine_threadsafe(
            _ws_broadcast(save_id, {"type": "ai_debug", "data": debug}),
            _event_loop,
        )


async def _ws_broadcast(save_id: str, msg: dict):
    """通用 WebSocket 广播"""
    if save_id not in ws_connections:
        return
    dead = []
    for ws in ws_connections[save_id]:
        try:
            await ws.send_json(msg)
        except:
            dead.append(ws)
    for ws in dead:
        ws_connections[save_id].remove(ws)


# ═══════════════════════════════════════════
# 静态文件 + SPA 路由
# ═══════════════════════════════════════════

WEB_DIR = os.path.join(os.path.dirname(__file__), "..", "web")
if os.path.exists(WEB_DIR):
    from fastapi.responses import FileResponse

    @app.get("/")
    async def root():
        return FileResponse(os.path.join(WEB_DIR, "index.html"))

    # SPA: /game/{id} → index.html（必须在 WebSocket 路由之后生效）
    @app.get("/game/{save_id}")
    async def game_spa(save_id: str):
        return FileResponse(os.path.join(WEB_DIR, "index.html"))


# ═══════════════════════════════════════════
# 启动
# ═══════════════════════════════════════════
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8766)
