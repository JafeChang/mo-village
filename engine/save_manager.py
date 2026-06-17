"""
墨乡 — 存档管理 (SQLite)
"""
import sqlite3
import json
import os
from datetime import datetime
from engine.game_engine import GameState

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "mo_village.db")


def _conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("""
        CREATE TABLE IF NOT EXISTS saves (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '新存档',
            state_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    c.commit()
    return c


def list_saves() -> list[dict]:
    """列出所有存档"""
    c = _conn()
    rows = c.execute("SELECT id, name, state_json, created_at, updated_at FROM saves ORDER BY updated_at DESC").fetchall()
    c.close()
    result = []
    for r in rows:
        ai_running = False
        try:
            data = json.loads(r["state_json"])
            ai_running = data.get("ai_farmer_enabled", False)
        except:
            pass
        result.append({
            "id": r["id"],
            "name": r["name"],
            "created_at": r["created_at"],
            "updated_at": r["updated_at"],
            "ai_running": ai_running,
        })
    return result


def create_save(name: str = "新存档", ai_api_key: str = "") -> str:
    """创建新存档，返回 save_id"""
    import uuid
    save_id = uuid.uuid4().hex[:8]
    gs = GameState()
    gs.player.name = name
    gs.ai_api_key = ai_api_key
    now = datetime.now().isoformat()
    
    c = _conn()
    c.execute(
        "INSERT INTO saves (id, name, state_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
        (save_id, name, json.dumps(gs.to_dict(), ensure_ascii=False), now, now),
    )
    c.commit()
    c.close()
    return save_id


def load_save(save_id: str) -> GameState | None:
    """加载存档"""
    c = _conn()
    row = c.execute("SELECT state_json FROM saves WHERE id = ?", (save_id,)).fetchone()
    c.close()
    if not row:
        return None
    data = json.loads(row["state_json"])
    return GameState.from_dict(data)


def save_save(save_id: str, gs: GameState):
    """保存存档"""
    now = datetime.now().isoformat()
    c = _conn()
    c.execute(
        "UPDATE saves SET state_json = ?, updated_at = ? WHERE id = ?",
        (json.dumps(gs.to_dict(), ensure_ascii=False), now, save_id),
    )
    c.commit()
    c.close()


def delete_save(save_id: str):
    """删除存档"""
    c = _conn()
    c.execute("DELETE FROM saves WHERE id = ?", (save_id,))
    c.commit()
    c.close()


def rename_save(save_id: str, name: str):
    """重命名存档"""
    c = _conn()
    c.execute("UPDATE saves SET name = ? WHERE id = ?", (name, save_id))
    c.commit()
    c.close()
