# -*- coding: utf-8 -*-
"""
用户认证模块
"""
import json, hashlib, secrets, time
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
USERS_FILE = DATA_DIR / "users.json"
SESSIONS_FILE = DATA_DIR / "sessions.json"
DATA_DIR.mkdir(exist_ok=True)

def _load_json(path):
    if path.exists():
        return json.loads(path.read_text("utf-8"))
    return {}

def _save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def generate_token() -> str:
    return "tok_" + secrets.token_hex(16)

def register(username: str, password: str) -> dict:
    """注册新用户，返回 {ok, msg, user_id}"""
    users = _load_json(USERS_FILE)
    
    # 检查用户名是否已存在
    for uid, u in users.items():
        if u.get("username") == username:
            return {"ok": False, "msg": "用户名已存在"}
    
    if len(username) < 2 or len(password) < 4:
        return {"ok": False, "msg": "用户名至少2位，密码至少4位"}
    
    user_id = "u_" + secrets.token_hex(8)
    users[user_id] = {
        "username": username,
        "password_hash": hash_password(password),
        "role": "user",         # user / vip / admin
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "vip_expires": None,
        "daily_count": 0,
        "daily_date": "",
        "file_count": 0,
        "total_questions": 0,
    }
    _save_json(USERS_FILE, users)
    
    # 自动登录
    token = generate_token()
    sessions = _load_json(SESSIONS_FILE)
    sessions[token] = user_id
    _save_json(SESSIONS_FILE, sessions)
    
    return {"ok": True, "msg": "注册成功", "token": token, "user_id": user_id}

def login(username: str, password: str) -> dict:
    """登录，返回 {ok, msg, token, user_id}"""
    users = _load_json(USERS_FILE)
    for uid, u in users.items():
        if u.get("username") == username:
            if u["password_hash"] == hash_password(password):
                token = generate_token()
                sessions = _load_json(SESSIONS_FILE)
                sessions[token] = uid
                _save_json(SESSIONS_FILE, sessions)
                return {"ok": True, "msg": "登录成功", "token": token, "user_id": uid}
            else:
                return {"ok": False, "msg": "密码错误"}
    return {"ok": False, "msg": "用户不存在"}

def validate_token(token: str) -> str:
    """验证 token，返回 user_id 或 None"""
    if not token:
        return None
    sessions = _load_json(SESSIONS_FILE)
    return sessions.get(token)

def get_user(user_id: str) -> dict:
    """获取用户信息"""
    users = _load_json(USERS_FILE)
    return users.get(user_id)

def get_user_by_token(token: str) -> dict:
    """通过 token 获取用户信息"""
    uid = validate_token(token)
    if not uid:
        return None
    return get_user(uid)

def update_user(user_id: str, data: dict):
    """更新用户信息"""
    users = _load_json(USERS_FILE)
    if user_id in users:
        users[user_id].update(data)
        _save_json(USERS_FILE, users)

def get_all_users() -> dict:
    """获取所有用户（不含密码哈希）"""
    users = _load_json(USERS_FILE)
    safe = {}
    for uid, u in users.items():
        safe[uid] = {k: v for k, v in u.items() if k != "password_hash"}
    return safe

def logout(token: str):
    """登出"""
    sessions = _load_json(SESSIONS_FILE)
    sessions.pop(token, None)
    _save_json(SESSIONS_FILE, sessions)

def check_daily_limit(user_id: str, config: dict) -> dict:
    """检查每日限制，返回 {ok, remaining}"""
    user = get_user(user_id)
    if not user:
        return {"ok": False, "remaining": 0}
    
    today = time.strftime("%Y-%m-%d")
    if user.get("daily_date") != today:
        user["daily_count"] = 0
        user["daily_date"] = today
        update_user(user_id, {"daily_count": 0, "daily_date": today})
    
    # 确定限制
    if user.get("role") == "admin":
        limit = 999999
    elif user.get("role") == "vip":
        limit = config.get("vip_daily_limit", 999)
    else:
        limit = config.get("free_daily_limit", 10)
    
    remaining = limit - user.get("daily_count", 0)
    return {"ok": remaining > 0, "remaining": max(0, remaining)}

def increment_count(user_id: str):
    """增加用户当日使用次数"""
    user = get_user(user_id)
    if user:
        update_user(user_id, {"daily_count": user.get("daily_count", 0) + 1})
