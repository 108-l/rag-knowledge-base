# -*- coding: utf-8 -*-
"""
私域AI知识库系统 — 主服务
支持用户管理、数据隔离、会员限制、管理后台
"""
import sys, os, json, time, secrets
from pathlib import Path
current_dir = Path(__file__).parent
sys.path.insert(0, str(current_dir))

from fastapi import FastAPI, Request, UploadFile, Form, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn

import rag
import auth

# ─── 配置 ───
CONFIG_FILE = current_dir / "config.json"
DATA_DIR = current_dir / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
DATA_DIR.mkdir(exist_ok=True)
UPLOAD_DIR.mkdir(exist_ok=True)

DEFAULT_CONFIG = {
    "api_key": "",
    "model": "deepseek-v4-flash",
    "api_url": "https://api.deepseek.com/v1",
    "admin_password": "admin888",
    "free_daily_limit": 10,
    "vip_daily_limit": 200,
    "allow_register": True,
}

def load_server_config():
    if CONFIG_FILE.exists():
        try:
            cfg = json.loads(CONFIG_FILE.read_text("utf-8"))
            for k, v in DEFAULT_CONFIG.items():
                cfg.setdefault(k, v)
            return cfg
        except:
            pass
    return dict(DEFAULT_CONFIG)

def save_server_config(cfg: dict):
    CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), "utf-8")

app = FastAPI(title="私域AI知识库")

# ─── 中间件：提取token ───
def get_token(request: Request) -> str:
    return request.headers.get("Authorization", "").replace("Bearer ", "")

def require_user(request: Request):
    """要求登录，不通过则返回 None"""
    token = get_token(request)
    user = auth.get_user_by_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="未登录")
    user_id = auth.validate_token(token)
    return user_id, user

# ════════════════════════════════════════════════
# 前端 HTML 页面
# ════════════════════════════════════════════════

LOGIN_PAGE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>私域AI知识库</title>
<style>
*{margin:0;padding:0;box-sizing:border-box;}
body{font-family:-apple-system,sans-serif;background:#f0f2f5;height:100vh;display:flex;align-items:center;justify-content:center;}
.card{background:#fff;border-radius:16px;padding:32px 28px;width:360px;max-width:92vw;box-shadow:0 2px 12px rgba(0,0,0,0.08);}
.card h2{text-align:center;color:#333;margin-bottom:24px;}
.card input{width:100%;padding:10px 14px;border:1px solid #ddd;border-radius:8px;font-size:15px;margin-bottom:12px;outline:none;}
.card input:focus{border-color:#4472C4;}
.card button{width:100%;padding:10px;background:#4472C4;color:#fff;border:none;border-radius:8px;font-size:15px;cursor:pointer;}
.card button:hover{background:#3568b0;}
.card .link{text-align:center;margin-top:12px;font-size:13px;color:#999;}
.card .link a{color:#4472C4;text-decoration:none;cursor:pointer;}
.card .error{color:#e74c3c;font-size:13px;text-align:center;margin-bottom:8px;display:none;}
</style>
</head>
<body>
<div class="card" id="loginBox">
  <h2>🔐 私域AI知识库</h2>
  <div class="error" id="errMsg"></div>
  <input id="username" placeholder="用户名" autocomplete="username">
  <input id="password" type="password" placeholder="密码" autocomplete="current-password" onkeydown="if(event.key=='Enter') doLogin()">
  <button onclick="doLogin()">登 录</button>
  <div class="link">没有账号？<a onclick="showRegister()">注册</a></div>
</div>
<div class="card" id="regBox" style="display:none;">
  <h2>📝 注册</h2>
  <div class="error" id="regErr"></div>
  <input id="regUser" placeholder="用户名（2位以上）">
  <input id="regPass" type="password" placeholder="密码（4位以上）">
  <input id="regPass2" type="password" placeholder="确认密码" onkeydown="if(event.key=='Enter') doRegister()">
  <button onclick="doRegister()">注 册</button>
  <div class="link">已有账号？<a onclick="showLogin()">登录</a></div>
</div>
<script>
const TOKEN_KEY = 'ai_kb_token';
const token = localStorage.getItem(TOKEN_KEY);
if (token) {
  fetch('/api/me', {headers:{'Authorization':'Bearer '+token}}).then(r=>r.json()).then(d=>{if(d.username) location.href='/chat'}).catch(()=>{});
}
function showRegister(){document.getElementById('loginBox').style.display='none';document.getElementById('regBox').style.display='block';}
function showLogin(){document.getElementById('loginBox').style.display='block';document.getElementById('regBox').style.display='none';}
function doLogin(){
  const u=document.getElementById('username').value.trim(),p=document.getElementById('password').value;
  if(!u||!p) return showErr('loginBox','请填写完整');
  fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:u,password:p})})
  .then(r=>r.json()).then(d=>{
    if(d.ok){localStorage.setItem(TOKEN_KEY,d.token);location.href='/chat';}
    else showErr('loginBox',d.msg);
  });
}
function doRegister(){
  const u=document.getElementById('regUser').value.trim(),p=document.getElementById('regPass').value,p2=document.getElementById('regPass2').value;
  if(p!==p2) return showErr('regBox','两次密码不一致');
  if(!u||!p) return showErr('regBox','请填写完整');
  fetch('/api/register',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:u,password:p})})
  .then(r=>r.json()).then(d=>{
    if(d.ok){localStorage.setItem(TOKEN_KEY,d.token);location.href='/chat';}
    else showErr('regBox',d.msg);
  });
}
function showErr(box,msg){const e=document.querySelector('#'+box+' .error');e.textContent=msg;e.style.display='block';setTimeout(()=>e.style.display='none',3000);}
</script>
</body>
</html>"""

CHAT_PAGE_TEMPLATE = """
<!DOCTYPE html>
<html lang="CHN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>AI知识库 - __USERNAME__</title>
<style>
*{margin:0;padding:0;box-sizing:border-box;}
body{font-family:-apple-system,sans-serif;background:#f5f5f5;height:100vh;display:flex;flex-direction:column;}
.header{background:#4472C4;color:#fff;padding:12px 16px;display:flex;align-items:center;justify-content:space-between;flex-shrink:0;}
.header .title{font-size:17px;font-weight:bold;}
.header .user-info{font-size:13px;display:flex;align-items:center;gap:12px;}
.header .user-info .role{background:rgba(255,255,255,0.2);padding:2px 8px;border-radius:10px;font-size:12px;}
.header a{color:#fff;text-decoration:none;font-size:13px;opacity:0.8;}
.header a:hover{opacity:1;}
.upload-bar{padding:10px 16px;background:#fff;border-bottom:1px solid #eee;display:flex;gap:8px;flex-shrink:0;align-items:center;flex-wrap:wrap;}
.upload-bar label{padding:7px 12px;background:#f0f0f0;border-radius:6px;font-size:13px;color:#666;cursor:pointer;white-space:nowrap;}
.upload-bar input[type="file"]{display:none;}
.upload-bar .kb-info{font-size:12px;color:#999;margin-left:auto;}
.chat-area{flex:1;overflow-y:auto;padding:12px 16px;}
.msg{margin-bottom:14px;display:flex;flex-direction:column;}
.msg.user{align-items:flex-end;}
.msg.bot{align-items:flex-start;}
.msg .bubble{max-width:85%;padding:10px 14px;border-radius:12px;font-size:15px;line-height:1.6;white-space:pre-wrap;word-break:break-word;}
.msg.user .bubble{background:#4472C4;color:#fff;border-bottom-right-radius:4px;}
.msg.bot .bubble{background:#fff;color:#333;border-bottom-left-radius:4px;box-shadow:0 1px 3px rgba(0,0,0,0.1);}
.msg .file-info{font-size:12px;color:#999;margin-bottom:4px;padding:0 4px;}
.input-bar{padding:10px 16px;background:#fff;border-top:1px solid #eee;display:flex;gap:8px;flex-shrink:0;}
.input-bar input{flex:1;padding:10px 14px;border:1px solid #ddd;border-radius:20px;font-size:15px;outline:none;}
.input-bar input:focus{border-color:#4472C4;}
.input-bar button{padding:10px 20px;background:#4472C4;color:#fff;border:none;border-radius:20px;font-size:15px;cursor:pointer;}
.count-bar{text-align:center;font-size:12px;color:#999;padding:6px;flex-shrink:0;background:#fafafa;}
.loading{text-align:center;color:#999;padding:20px;font-size:14px;}
</style>
</head>
<body>
<div class="header">
  <div class="title">📚 私域AI知识库</div>
  <div class="user-info">
    <span id="headerUsername">加载中...</span>
    <span class="role" id="headerRole"></span>
    <a href="/api/logout" onclick="event.preventDefault();logout()">退出</a>
    <a href="/admin" id="headerAdmin" style="display:none">管理后台</a>
  </div>
</div>
<div class="upload-bar">
  <form id="uploadForm" enctype="multipart/form-data">
    <label>📁 上传文件<input type="file" name="file" onchange="uploadFile(this)"></label>
  </form>
  <span class="kb-info" id="kbInfo"></span>
</div>
<div class="chat-area" id="chatArea">
  <div class="msg bot"><div class="bubble">欢迎！上传文件后即可开始提问。</div></div>
</div>
<div class="count-bar" id="countBar">今日剩余: -- 次</div>
<div class="input-bar">
  <input id="questionInput" placeholder="输入问题..." onkeydown="if(event.key==='Enter') send()">
  <button onclick="send()">发送</button>
</div>
<script>
const TOKEN = localStorage.getItem('ai_kb_token');
if(!TOKEN) location.href='/';

// 加载用户信息
async function loadUserInfo(){
  const r=await fetch('/api/me',{headers:{'Authorization':'Bearer '+TOKEN}});
  const d=await r.json();
  if(d.username){
    document.getElementById('headerUsername').textContent=d.username;
    const badge={'user':'普通','vip':'VIP','admin':'管理员'}[d.role]||'普通';
    document.getElementById('headerRole').textContent=badge;
    if(d.role==='admin') document.getElementById('headerAdmin').style.display='';
  }
}

async function uploadFile(input){
  const file=input.files[0]; if(!file) return;
  const form=new FormData(); form.append('file',file);
  const chat=document.getElementById('chatArea');
  chat.innerHTML+='<div class="msg user"><div class="file-info">📎 '+file.name+'</div><div class="bubble">上传中...</div></div>';
  chat.scrollTop=chat.scrollHeight;
  const r=await fetch('/api/upload',{method:'POST',headers:{'Authorization':'Bearer '+TOKEN},body:form});
  const d=await r.json();
  chat.lastElementChild.innerHTML='<div class="msg user"><div class="file-info">📎 '+file.name+'</div><div class="bubble">'+(d.ok?'✅ 已学习':'❌ '+d.msg)+'</div></div>';
  if(d.ok){
    chat.innerHTML+='<div class="msg bot"><div class="bubble">'+d.msg+'</div></div>';
    updateKbInfo();
  }
  chat.scrollTop=chat.scrollHeight;
  updateCount();
}

async function send(){
  const inp=document.getElementById('questionInput');
  const q=inp.value.trim(); if(!q) return;
  inp.value='';
  const chat=document.getElementById('chatArea');
  chat.innerHTML+='<div class="msg user"><div class="bubble">'+q+'</div></div>';
  chat.innerHTML+='<div class="loading" id="loading">🤔 思考中...</div>';
  chat.scrollTop=chat.scrollHeight;
  const r=await fetch('/api/ask',{method:'POST',headers:{'Content-Type':'application/json','Authorization':'Bearer '+TOKEN},body:JSON.stringify({question:q})});
  const d=await r.json();
  document.getElementById('loading')?.remove();
  chat.innerHTML+='<div class="msg bot"><div class="bubble">'+d.answer+'</div></div>';
  chat.scrollTop=chat.scrollHeight;
  updateCount();
}

async function updateCount(){
  const r=await fetch('/api/limit',{headers:{'Authorization':'Bearer '+TOKEN}});
  const d=await r.json();
  document.getElementById('countBar').textContent='今日剩余: '+d.remaining+' 次'+(d.role==='vip'?' (VIP)':'');
}

async function updateKbInfo(){
  const r=await fetch('/api/kb-stats',{headers:{'Authorization':'Bearer '+TOKEN}});
  const d=await r.json();
  document.getElementById('kbInfo').textContent='📄 '+d.files+'个文件 / '+d.chunks+'个知识块';
}

function logout(){localStorage.removeItem('ai_kb_token');location.href='/';}
loadUserInfo();
updateCount();
updateKbInfo();
</script>
</body>
</html>
"""

ADMIN_PAGE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>管理后台 - 私域AI知识库</title>
<style>
*{margin:0;padding:0;box-sizing:border-box;}
body{font-family:-apple-system,sans-serif;background:#f0f2f5;padding:20px;max-width:1200px;margin:0 auto;}
h1{font-size:22px;color:#333;margin-bottom:16px;}
h2{font-size:17px;color:#555;margin:20px 0 12px;padding-bottom:6px;border-bottom:1px solid #eee;}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:20px;}
.stat-card{background:#fff;border-radius:12px;padding:16px;text-align:center;box-shadow:0 1px 4px rgba(0,0,0,0.06);}
.stat-card .num{font-size:28px;font-weight:bold;color:#4472C4;}
.stat-card .label{font-size:13px;color:#999;margin-top:4px;}
.card{background:#fff;border-radius:12px;padding:20px;margin-bottom:16px;box-shadow:0 1px 4px rgba(0,0,0,0.06);}
table{width:100%;border-collapse:collapse;font-size:14px;}
th,td{padding:8px 10px;text-align:left;border-bottom:1px solid #f0f0f0;}
th{color:#999;font-weight:normal;font-size:12px;}
tr:hover{background:#f8f9ff;}
.config-row{display:flex;gap:12px;margin-bottom:10px;align-items:center;flex-wrap:wrap;}
.config-row label{font-size:13px;color:#666;min-width:120px;}
.config-row input{flex:1;min-width:200px;padding:8px 12px;border:1px solid #ddd;border-radius:6px;font-size:14px;}
.config-row input:focus{border-color:#4472C4;outline:none;}
.btn{padding:8px 20px;background:#4472C4;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:14px;}
.btn:hover{background:#3568b0;}
.btn.danger{background:#e74c3c;}
.btn.danger:hover{background:#c0392b;}
.status{color:#27ae60;font-size:13px;margin-left:8px;}
select{padding:8px 12px;border:1px solid #ddd;border-radius:6px;font-size:14px;}
</style>
</head>
<body>
<h1>⚙️ 管理后台</h1>

<div id="statsArea"></div>

<div class="card">
<h2>📊 用户列表</h2>
<div id="userTable"><table><tr><th>用户名</th><th>角色</th><th>今日次数</th><th>总问题数</th><th>注册时间</th><th>操作</th></tr></table></div>
</div>

<div class="card">
<h2>⚙️ 系统配置</h2>
<div class="config-row"><label>API Key</label><input id="cfgKey" type="password" placeholder="留空不修改"><span class="status" id="keyStatus">已配置</span></div>
<div class="config-row"><label>Model</label><input id="cfgModel" placeholder="deepseek-v4-flash"></div>
<div class="config-row"><label>API URL</label><input id="cfgUrl" placeholder="https://api.deepseek.com/v1"></div>
<div class="config-row"><label>管理员密码</label><input id="cfgAdminPwd" type="password" placeholder="留空不修改"></div>
<div class="config-row"><label>免费用户每日上限</label><input id="cfgFreeLimit" type="number" min="1" max="100"></div>
<div class="config-row"><label>VIP用户每日上限</label><input id="cfgVipLimit" type="number" min="1" max="99999"></div>
<div class="config-row"><label>允许注册</label>
  <select id="cfgRegister"><option value="true">开启</option><option value="false">关闭</option></select>
</div>
<button class="btn" onclick="saveConfig()">保存配置</button>
</div>

<script>
const TOKEN = localStorage.getItem('ai_kb_token');
if(!TOKEN) location.href='/';
const ADMIN_TOKEN = TOKEN;

async function load(){{
  await loadStats();
  await loadUsers();
  await loadConfig();
}}
async function loadStats(){{
  const r=await fetch('/api/admin/stats',{{headers:{{'Authorization':'Bearer '+ADMIN_TOKEN}}}});
  if(r.status===403){{ location.href='/chat'; return; }}
  const d=await r.json();
  document.getElementById('statsArea').innerHTML=`<div class="stats">
    <div class="stat-card"><div class="num">${{d.total_users}}</div><div class="label">总用户</div></div>
    <div class="stat-card"><div class="num">${{d.active_today}}</div><div class="label">今日活跃</div></div>
    <div class="stat-card"><div class="num">${{d.total_questions}}</div><div class="label">总问答</div></div>
    <div class="stat-card"><div class="num">${{d.total_files}}</div><div class="label">总文件数</div></div>
    <div class="stat-card"><div class="num">${{d.vip_count}}</div><div class="label">VIP用户</div></div>
  </div>`;
}}
async function loadUsers(){{
  const r=await fetch('/api/admin/users',{{headers:{{'Authorization':'Bearer '+ADMIN_TOKEN}}}});
  const users=await r.json();
  let html='<table><tr><th>用户名</th><th>角色</th><th>今日次数</th><th>总问题</th><th>文件</th><th>注册时间</th><th>操作</th></tr>';
  for(const [uid,u] of Object.entries(users)){{
    html+=`<tr>
      <td>${{u.username}}</td>
      <td><select onchange="setRole('${{uid}}',this.value)">
        <option value="user" ${{u.role==='user'?'selected':''}}>普通</option>
        <option value="vip" ${{u.role==='vip'?'selected':''}}>VIP</option>
        <option value="admin" ${{u.role==='admin'?'selected':''}}>管理员</option>
      </select></td>
      <td>${{u.daily_count||0}}</td>
      <td>${{u.total_questions||0}}</td>
      <td>${{u.file_count||0}}</td>
      <td>${{u.created_at||'-'}}</td>
      <td><button class="btn danger" style="padding:4px 10px;font-size:12px;" onclick="deleteUser('${{uid}}')">删除</button></td>
    </tr>`;
  }}
  html+='</table>';
  document.getElementById('userTable').innerHTML=html;
}}
async function setRole(uid,role){{
  await fetch('/api/admin/set-role',{{method:'POST',headers:{{'Content-Type':'application/json','Authorization':'Bearer '+ADMIN_TOKEN}},body:JSON.stringify({{user_id:uid,role:role}})}});
  loadUsers();
}}
async function deleteUser(uid){{
  if(!confirm('确定删除该用户及其所有知识库？')) return;
  await fetch('/api/admin/delete-user',{{method:'POST',headers:{{'Content-Type':'application/json','Authorization':'Bearer '+ADMIN_TOKEN}},body:JSON.stringify({{user_id:uid}})}});
  loadUsers();
  loadStats();
}}
async function loadConfig(){{
  const r=await fetch('/api/admin/config',{{headers:{{'Authorization':'Bearer '+ADMIN_TOKEN}}}});
  const d=await r.json();
  document.getElementById('cfgModel').value=d.model||'';
  document.getElementById('cfgUrl').value=d.api_url||'';
  document.getElementById('cfgFreeLimit').value=d.free_daily_limit||10;
  document.getElementById('cfgVipLimit').value=d.vip_daily_limit||999;
  document.getElementById('cfgRegister').value=d.allow_register?'true':'false';
  document.getElementById('keyStatus').textContent=d.api_key?'✅ 已配置':'⚠️ 未配置';
}}
async function saveConfig(){{
  const body={{}};
  const key=document.getElementById('cfgKey').value.trim();
  if(key) body.api_key=key;
  const pwd=document.getElementById('cfgAdminPwd').value.trim();
  if(pwd) body.admin_password=pwd;
  body.model=document.getElementById('cfgModel').value.trim();
  body.api_url=document.getElementById('cfgUrl').value.trim();
  body.free_daily_limit=parseInt(document.getElementById('cfgFreeLimit').value)||10;
  body.vip_daily_limit=parseInt(document.getElementById('cfgVipLimit').value)||999;
  body.allow_register=document.getElementById('cfgRegister').value==='true';
  const r=await fetch('/api/admin/config',{{method:'POST',headers:{{'Content-Type':'application/json','Authorization':'Bearer '+ADMIN_TOKEN}},body:JSON.stringify(body)}});
  const d=await r.json();
  if(d.ok) alert('保存成功'); else alert('保存失败: '+d.msg);
  loadConfig();
}}
load();
</script>
</body>
</html>"""

# ════════════════════════════════════════════════
# 路由
# ════════════════════════════════════════════════

@app.get("/")
async def home():
    return HTMLResponse(LOGIN_PAGE)

@app.get("/chat")
async def chat_page(request: Request):
    # 页面本身不需要服务端鉴权，前端 JS 控制
    # 返回默认模板，JS 动态更新用户信息
    return HTMLResponse(CHAT_PAGE_TEMPLATE)

@app.get("/admin")
async def admin_page(request: Request):
    token = get_token(request)
    user = auth.get_user_by_token(token)
    if not user or user.get("role") != "admin":
        return HTMLResponse(LOGIN_PAGE)
    return HTMLResponse(ADMIN_PAGE)

# ─── API ───

@app.get("/api/me")
async def api_me(request: Request):
    user = auth.get_user_by_token(get_token(request))
    if user:
        return {"username": user.get("username"), "role": user.get("role")}
    return {"error": "未登录"}

@app.post("/api/register")
async def api_register(data: dict):
    cfg = load_server_config()
    if not cfg.get("allow_register", True):
        return {"ok": False, "msg": "注册已关闭，请联系管理员"}
    username = data.get("username", "").strip()
    password = data.get("password", "")
    result = auth.register(username, password)
    if result["ok"]:
        return {"ok": True, "msg": "注册成功", "token": result["token"]}
    return {"ok": False, "msg": result["msg"]}

@app.post("/api/login")
async def api_login(data: dict):
    username = data.get("username", "").strip()
    password = data.get("password", "")
    result = auth.login(username, password)
    if result["ok"]:
        return {"ok": True, "msg": "登录成功", "token": result["token"]}
    return {"ok": False, "msg": result["msg"]}

@app.get("/api/logout")
async def api_logout(request: Request):
    auth.logout(get_token(request))
    return {"ok": True}

@app.get("/api/limit")
async def api_limit(request: Request):
    token = get_token(request)
    user = auth.get_user_by_token(token)
    if not user:
        return JSONResponse({"remaining": 0}, status_code=401)
    user_id = auth.validate_token(token)
    cfg = load_server_config()
    result = auth.check_daily_limit(user_id, cfg)
    return {"remaining": result["remaining"], "role": user.get("role", "user")}

@app.post("/api/upload")
async def api_upload(request: Request, file: UploadFile):
    token = get_token(request)
    user = auth.get_user_by_token(token)
    if not user:
        return JSONResponse({"ok": False, "msg": "未登录"}, status_code=401)
    user_id = auth.validate_token(token)
    
    # 检查限制
    cfg = load_server_config()
    limit_result = auth.check_daily_limit(user_id, cfg)
    if not limit_result["ok"]:
        return {"ok": False, "msg": f"今日免费次数已用完（{cfg.get('free_daily_limit', 10)}次），升级VIP可继续使用"}
    
    ext = Path(file.filename).suffix.lower()
    if ext not in (".pdf", ".docx", ".xlsx", ".xls", ".txt", ".md", ".csv"):
        return {"ok": False, "msg": "不支持的文件格式，仅支持 PDF/DOCX/XLSX/TXT/MD/CSV"}
    
    # 保存到用户独立目录
    user_upload_dir = UPLOAD_DIR / user_id
    user_upload_dir.mkdir(parents=True, exist_ok=True)
    save_name = f"{int(time.time())}_{file.filename}"
    save_path = user_upload_dir / save_name
    content = await file.read()
    save_path.write_bytes(content)
    
    # 学习
    rag.learn_files([str(save_path)], user_id)
    
    # 更新统计
    u = auth.get_user(user_id)
    auth.update_user(user_id, {"file_count": (u.get("file_count", 0) + 1)})
    auth.increment_count(user_id)
    
    return {"ok": True, "msg": f"✅ {file.filename} 学习完成，可以提问了"}

@app.post("/api/ask")
async def api_ask(request: Request, data: dict):
    token = get_token(request)
    user = auth.get_user_by_token(token)
    if not user:
        return JSONResponse({"answer": "请先登录"}, status_code=401)
    user_id = auth.validate_token(token)
    
    question = data.get("question", "").strip()
    if not question:
        return {"answer": "请输入问题"}
    
    cfg = load_server_config()
    limit_result = auth.check_daily_limit(user_id, cfg)
    if not limit_result["ok"]:
        return {"answer": f"今日免费次数已用完（{cfg.get('free_daily_limit', 10)}次），升级VIP可继续使用"}
    
    answer = rag.ask(question, user_id)
    auth.increment_count(user_id)
    
    # 更新总问题数
    u = auth.get_user(user_id)
    auth.update_user(user_id, {"total_questions": (u.get("total_questions", 0) + 1)})
    
    return {"answer": answer}

@app.get("/api/kb-stats")
async def api_kb_stats(request: Request):
    token = get_token(request)
    user_id = auth.validate_token(token)
    if not user_id:
        return JSONResponse({"error": "未登录"}, status_code=401)
    stats = rag.get_stats(user_id)
    return stats

# ─── 管理后台 API ───

@app.get("/api/admin/stats")
async def api_admin_stats(request: Request):
    token = get_token(request)
    user = auth.get_user_by_token(token)
    if not user or user.get("role") != "admin":
        return JSONResponse({"error": "无权访问"}, status_code=403)
    
    users = auth.get_all_users()
    today = time.strftime("%Y-%m-%d")
    total_users = len(users)
    active_today = sum(1 for u in users.values() if u.get("daily_date") == today)
    total_questions = sum(u.get("total_questions", 0) for u in users.values())
    total_files = sum(u.get("file_count", 0) for u in users.values())
    vip_count = sum(1 for u in users.values() if u.get("role") == "vip")
    
    return {
        "total_users": total_users,
        "active_today": active_today,
        "total_questions": total_questions,
        "total_files": total_files,
        "vip_count": vip_count,
    }

@app.get("/api/admin/users")
async def api_admin_users(request: Request):
    token = get_token(request)
    user = auth.get_user_by_token(token)
    if not user or user.get("role") != "admin":
        return JSONResponse({"error": "无权访问"}, status_code=403)
    return auth.get_all_users()

@app.post("/api/admin/set-role")
async def api_admin_set_role(request: Request, data: dict):
    token = get_token(request)
    user = auth.get_user_by_token(token)
    if not user or user.get("role") != "admin":
        return JSONResponse({"error": "无权访问"}, status_code=403)
    
    target_id = data.get("user_id")
    new_role = data.get("role")
    if new_role not in ("user", "vip", "admin"):
        return {"ok": False, "msg": "无效角色"}
    auth.update_user(target_id, {"role": new_role})
    return {"ok": True}

@app.post("/api/admin/delete-user")
async def api_admin_delete_user(request: Request, data: dict):
    token = get_token(request)
    user = auth.get_user_by_token(token)
    if not user or user.get("role") != "admin":
        return JSONResponse({"error": "无权访问"}, status_code=403)
    
    target_id = data.get("user_id")
    # 删除知识库
    import shutil
    kb_dir = rag.get_user_knowledge_dir(target_id)
    if kb_dir.exists():
        shutil.rmtree(kb_dir)
    upload_dir = UPLOAD_DIR / target_id
    if upload_dir.exists():
        shutil.rmtree(upload_dir)
    
    # 从用户列表删除
    users_file = auth.DATA_DIR / "users.json"
    users = json.loads(users_file.read_text("utf-8"))
    users.pop(target_id, None)
    users_file.write_text(json.dumps(users, ensure_ascii=False, indent=2), "utf-8")
    
    return {"ok": True}

@app.get("/api/admin/config")
async def api_admin_get_config(request: Request):
    token = get_token(request)
    user = auth.get_user_by_token(token)
    if not user or user.get("role") != "admin":
        return JSONResponse({"error": "无权访问"}, status_code=403)
    
    cfg = load_server_config()
    safe_cfg = {k: v for k, v in cfg.items()}
    if safe_cfg.get("api_key"):
        safe_cfg["api_key"] = safe_cfg["api_key"][:8] + "..."  # 部分隐藏
    return safe_cfg

@app.post("/api/admin/config")
async def api_admin_save_config(request: Request, data: dict):
    token = get_token(request)
    user = auth.get_user_by_token(token)
    if not user or user.get("role") != "admin":
        return JSONResponse({"error": "无权访问"}, status_code=403)
    
    cfg = load_server_config()
    if data.get("api_key"):
        cfg["api_key"] = data["api_key"]
    if data.get("admin_password"):
        cfg["admin_password"] = data["admin_password"]
    if data.get("model"):
        cfg["model"] = data["model"]
    if data.get("api_url"):
        cfg["api_url"] = data["api_url"]
    if data.get("free_daily_limit"):
        cfg["free_daily_limit"] = int(data["free_daily_limit"])
    if data.get("vip_daily_limit"):
        cfg["vip_daily_limit"] = int(data["vip_daily_limit"])
    if "allow_register" in data:
        cfg["allow_register"] = bool(data["allow_register"])
    
    save_server_config(cfg)
    return {"ok": True, "msg": "保存成功"}


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    
    # 初始化管理员（首次启动）
    users = json.loads((auth.DATA_DIR / "users.json").read_text("utf-8")) if (auth.DATA_DIR / "users.json").exists() else {}
    has_admin = any(u.get("role") == "admin" for u in users.values())
    if not has_admin:
        cfg = load_server_config()
        admin_pwd = cfg.get("admin_password", "admin888")
        result = auth.register("admin", admin_pwd)
        if result["ok"]:
            auth.update_user(result["user_id"], {"role": "admin"})
            print(f"  👑 管理员账号: admin / {admin_pwd}")
    
    print(f"🌐 私域AI知识库 → http://127.0.0.1:{port}")
    print(f"📱 手机访问: http://你的IP:{port}")
    print(f"⚙️  管理后台: 登录admin后访问 /admin")
    uvicorn.run(app, host="0.0.0.0", port=port)
