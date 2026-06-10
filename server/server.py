#!/usr/bin/env python3
"""Interview Summary — MySQL backend + static frontend."""
from __future__ import annotations

import datetime, decimal, hashlib, json, os, re, time, uuid, urllib.request, urllib.error
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    import pymysql
    import pymysql.cursors
except ImportError:
    pymysql = None

ROOT = Path(__file__).resolve().parents[1]
PORT = int(os.getenv("PORT", "8030"))
TOKEN_EXPIRY = 14 * 24 * 3600
MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "lt_user")
MYSQL_PASS = os.getenv("MYSQL_PASS", "")
MYSQL_DB = os.getenv("MYSQL_DB", "learning_tracker")


def now_dt(): return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
def new_id(): return uuid.uuid4().hex[:16]

def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or uuid.uuid4().hex[:16]
    return f"{salt}:{hashlib.sha256((salt + password).encode()).hexdigest()}"

def verify_password(password: str, stored: str) -> bool:
    try:
        salt, _ = stored.split(":", 1)
        return hash_password(password, salt) == stored
    except Exception:
        return False

def get_db():
    if pymysql is None:
        raise RuntimeError("pymysql not installed")
    return pymysql.connect(host=MYSQL_HOST, port=MYSQL_PORT, user=MYSQL_USER, password=MYSQL_PASS,
                           database=MYSQL_DB, charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor,
                           autocommit=False)

def init_mysql():
    conn = get_db(); cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS interview_users(
          id VARCHAR(64) PRIMARY KEY, username VARCHAR(100) NOT NULL UNIQUE,
          password_hash VARCHAR(255) NOT NULL, role VARCHAR(20) DEFAULT 'user',
          created_at DATETIME, updated_at DATETIME
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS interview_tokens(
          token VARCHAR(128) PRIMARY KEY, user_id VARCHAR(64) NOT NULL, expires_at BIGINT NOT NULL,
          FOREIGN KEY(user_id) REFERENCES interview_users(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS interviews(
          id VARCHAR(64) PRIMARY KEY, user_id VARCHAR(64) NOT NULL,
          company VARCHAR(200) NOT NULL, position VARCHAR(200) NOT NULL,
          interview_date DATE NULL, round_name VARCHAR(100) DEFAULT '', interview_type VARCHAR(100) DEFAULT '',
          result_status VARCHAR(50) DEFAULT '进行中', overall_score INT DEFAULT 0,
          jd_text MEDIUMTEXT, raw_notes MEDIUMTEXT, optimized_summary MEDIUMTEXT,
          strengths MEDIUMTEXT, weaknesses MEDIUMTEXT, follow_up_plan MEDIUMTEXT, keywords_json JSON NULL,
          created_at DATETIME, updated_at DATETIME,
          FOREIGN KEY(user_id) REFERENCES interview_users(id) ON DELETE CASCADE,
          INDEX idx_interviews_user(user_id), INDEX idx_interviews_date(interview_date)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS interview_questions(
          id VARCHAR(64) PRIMARY KEY, interview_id VARCHAR(64) NOT NULL, user_id VARCHAR(64) NOT NULL,
          question TEXT NOT NULL, answer MEDIUMTEXT, optimized_answer MEDIUMTEXT,
          category VARCHAR(100) DEFAULT '', score INT DEFAULT 0, order_index INT DEFAULT 0,
          created_at DATETIME, updated_at DATETIME,
          FOREIGN KEY(interview_id) REFERENCES interviews(id) ON DELETE CASCADE,
          FOREIGN KEY(user_id) REFERENCES interview_users(id) ON DELETE CASCADE,
          INDEX idx_questions_interview(interview_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("SELECT COUNT(*) cnt FROM interview_users")
    if cur.fetchone()["cnt"] == 0:
        uid = new_id(); user = os.getenv("ADMIN_USERNAME", "admin@cpaas.io"); pwd = os.getenv("ADMIN_PASSWORD", "")
        ts = now_dt()
        cur.execute("INSERT INTO interview_users(id,username,password_hash,role,created_at,updated_at) VALUES(%s,%s,%s,%s,%s,%s)",
                    (uid, user, hash_password(pwd), "admin", ts, ts))
        print(f"created admin: {user}", flush=True)
    conn.commit(); conn.close()

def json_safe(obj):
    if isinstance(obj, decimal.Decimal): return float(obj)
    if isinstance(obj, (datetime.datetime, datetime.date)): return obj.isoformat()
    return str(obj)

def split_questions(raw: str):
    lines = [x.strip(" -•\t") for x in (raw or "").splitlines() if x.strip()]
    qs = []
    for line in lines:
        if "?" in line or "？" in line or re.match(r"^(问|Q\d*|\d+[.、])", line, re.I):
            qs.append(re.sub(r"^(问[:：]?|Q\d*[:：]?|\d+[.、])\s*", "", line)[:500])
    return qs[:20]

def category_for(q: str):
    ql=q.lower()
    pairs=[("Kubernetes/云原生", "k8s kubernetes pod deployment service ingress cni csi etcd kubelet 容器 云原生"),
           ("GPU/AI Infra", "gpu cuda mig hami nvidia ai 训练 推理 device plugin"),
           ("测试方法", "测试 用例 自动化 pytest 质量 覆盖率 回归 性能 压测"),
           ("安全", "安全 rbac cks networkpolicy kyverno opa 镜像 漏洞 权限"),
           ("项目经历", "项目 经历 负责 难点 成果 团队 协作"),
           ("行为面试", "离职 缺点 优点 薪资 职业 规划 冲突")]
    for name, keys in pairs:
        if any(k in ql for k in keys.split()): return name
    return "通用"

def improve_answer(question: str, answer: str):
    ans = (answer or "").strip()
    if not ans:
        return "建议按 STAR 结构补充：场景(S) → 任务(T) → 你的动作(A) → 可量化结果(R)。"
    add = []
    if not re.search(r"\d+|%|倍|分钟|小时|天|周", ans): add.append("补一个数字：覆盖率、缺陷数、耗时、稳定性提升或故障恢复时间。")
    if not any(x in ans for x in ["我负责", "我主导", "我设计", "我排查", "我推动"]): add.append("强调你的个人贡献，避免只说团队做了什么。")
    if not any(x in ans for x in ["结果", "最终", "提升", "降低", "减少", "解决"]): add.append("结尾落到结果：业务收益、质量收益或风险降低。")
    prefix = f"面试官问：{question}\n优化回答："
    return prefix + ans + ("\n强化建议：" + "；".join(add) if add else "\n强化建议：这段回答已有结构，面试时控制在 90 秒内。")

def heuristic_analysis(company, position, jd, notes, questions):
    text = f"{jd}\n{notes}".lower()
    keywords=[]
    for k in ["kubernetes","k8s","docker","containerd","helm","prometheus","grafana","cicd","jenkins","gitlab","pytest","python","go","gpu","nvidia","hami","cka","cks","rbac","networkpolicy","kyverno","安全","自动化","性能","压测"]:
        if k in text: keywords.append(k)
    score = min(95, 45 + len(keywords)*3 + min(20, len(notes)//300))
    strengths=[]
    if any(k in keywords for k in ["kubernetes","k8s","cka","cks"]): strengths.append("云原生/Kubernetes 背景与岗位关键词匹配，可主动强调 CKA/CKS 与平台测试经验。")
    if any(k in keywords for k in ["gpu","nvidia","hami"]): strengths.append("GPU/AI Infra 是差异化卖点，建议准备 HAMI/GPU 调度、隔离、稳定性测试案例。")
    if any(k in keywords for k in ["pytest","自动化","cicd","jenkins","gitlab"]): strengths.append("自动化与 CI/CD 能力匹配，回答时要给出框架、覆盖范围、收益数据。")
    if not strengths: strengths.append("已记录完整面试内容，可从项目经历、排障能力、测试方法三个方向提炼话术。")
    weaknesses=[]
    if not re.search(r"\d+|%", notes or ""): weaknesses.append("当前记录缺少量化结果，后续复盘要补：覆盖率、缺陷数、耗时、稳定性、成本等数字。")
    if len(questions) < 3: weaknesses.append("问题记录偏少，建议每次面试至少沉淀 5 个真实问题和你的回答。")
    if "gpu" not in text and "hami" not in text: weaknesses.append("如果目标是 AI Infra/GPU 测试，需主动把 GPU/HAMI 经历引到回答里。")
    summary = f"本次 {company} / {position} 面试应定位为：云原生平台质量工程师。核心讲法：先说明你做过平台级测试，再展开 K8s 安全、自动化、GPU/AI Infra 三条证据链。回答不要停留在功能测试，要强调排障、风险控制、自动化体系和生产稳定性。"
    plan = "1. 当天补齐真实问题、你的原回答、面试官追问。\n2. 每个关键问题改成 60-90 秒 STAR 回答，并加入数字。\n3. 准备 3 个固定故事：K8s 排障、安全策略验证、GPU/HAMI 测试。\n4. 下次面试前按岗位 JD 重排关键词，开场主动抛出最匹配的项目。"
    return {"score": score, "keywords": keywords[:20], "summary": summary, "strengths": "\n".join(strengths), "weaknesses": "\n".join(weaknesses), "plan": plan}

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw): super().__init__(*a, directory=str(ROOT), **kw)
    def log_message(self, fmt, *args): print(f"[{now_dt()}] {self.address_string()} {fmt%args}", flush=True)
    def send_json(self, status, payload):
        data=json.dumps(payload, ensure_ascii=False, default=json_safe).encode()
        self.send_response(status); self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin","*"); self.send_header("Access-Control-Allow-Headers","Content-Type,Authorization"); self.send_header("Access-Control-Allow-Methods","GET,POST,PUT,DELETE,OPTIONS")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def body(self):
        n=int(self.headers.get("Content-Length","0") or 0)
        return json.loads(self.rfile.read(n).decode() or "{}") if n else {}
    def user(self):
        auth=self.headers.get("Authorization","")
        if not auth.startswith("Bearer "): return None
        token=auth[7:]; conn=get_db(); cur=conn.cursor()
        cur.execute("SELECT u.* FROM interview_users u JOIN interview_tokens t ON t.user_id=u.id WHERE t.token=%s AND t.expires_at>%s", (token, int(time.time())))
        row=cur.fetchone(); conn.close(); return row
    def require(self):
        u=self.user()
        if not u: self.send_json(401,{"ok":False,"error":"请先登录"})
        return u
    def parts(self): return [p for p in self.path.split("?",1)[0].split("/") if p]
    def do_OPTIONS(self): self.send_json(200,{"ok":True})
    def do_GET(self):
        p=self.parts()
        if p[:2]==["api","health"]: return self.send_json(200,{"ok":True,"service":"interview-summary"})
        if p[:2]==["api","me"]:
            u=self.require(); return None if not u else self.send_json(200,{"ok":True,"user":{"username":u["username"],"role":u["role"]}})
        if p[:2]==["api","interviews"]:
            u=self.require();
            if not u: return
            conn=get_db(); cur=conn.cursor()
            if len(p)==2:
                cur.execute("SELECT id,company,position,interview_date,round_name,result_status,overall_score,created_at,updated_at FROM interviews WHERE user_id=%s ORDER BY COALESCE(interview_date, created_at) DESC, updated_at DESC", (u["id"],))
                rows=cur.fetchall(); conn.close(); return self.send_json(200,{"ok":True,"items":rows})
            iid=p[2]
            cur.execute("SELECT * FROM interviews WHERE id=%s AND user_id=%s", (iid,u["id"])); item=cur.fetchone()
            cur.execute("SELECT * FROM interview_questions WHERE interview_id=%s AND user_id=%s ORDER BY order_index,created_at", (iid,u["id"])); qs=cur.fetchall(); conn.close()
            return self.send_json(200,{"ok":bool(item),"item":item,"questions":qs})
        return super().do_GET()
    def do_POST(self):
        p=self.parts(); b=self.body()
        if p[:3]==["api","auth","register"]:
            username=b.get("username","").strip(); password=b.get("password","")
            if not username or len(password)<4: return self.send_json(400,{"ok":False,"error":"用户名和密码不能为空，密码至少4位"})
            conn=get_db(); cur=conn.cursor(); uid=new_id(); ts=now_dt()
            try:
                cur.execute("INSERT INTO interview_users(id,username,password_hash,role,created_at,updated_at) VALUES(%s,%s,%s,%s,%s,%s)",(uid,username,hash_password(password),"user",ts,ts)); conn.commit()
            except Exception: conn.rollback(); conn.close(); return self.send_json(409,{"ok":False,"error":"用户已存在"})
            conn.close(); return self.send_json(200,{"ok":True})
        if p[:3]==["api","auth","login"]:
            conn=get_db(); cur=conn.cursor(); cur.execute("SELECT * FROM interview_users WHERE username=%s",(b.get("username",""),)); u=cur.fetchone()
            if not u or not verify_password(b.get("password",""), u["password_hash"]): conn.close(); return self.send_json(401,{"ok":False,"error":"用户名或密码错误"})
            token=uuid.uuid4().hex+uuid.uuid4().hex; cur.execute("INSERT INTO interview_tokens(token,user_id,expires_at) VALUES(%s,%s,%s)",(token,u["id"],int(time.time())+TOKEN_EXPIRY)); conn.commit(); conn.close(); return self.send_json(200,{"ok":True,"token":token,"user":{"username":u["username"],"role":u["role"]}})
        if p[:2]==["api","interviews"]:
            u=self.require();
            if not u: return
            if len(p)==2: return self.save_interview(u,b)
            if len(p)==4 and p[3]=="analyze": return self.analyze_interview(u,p[2])
        return self.send_json(404,{"ok":False,"error":"not found"})
    def do_PUT(self):
        p=self.parts(); u=self.require()
        if not u: return
        if p[:2]==["api","interviews"] and len(p)==3: return self.save_interview(u,self.body(),p[2])
        return self.send_json(404,{"ok":False,"error":"not found"})
    def do_DELETE(self):
        p=self.parts(); u=self.require()
        if not u: return
        if p[:2]==["api","interviews"] and len(p)==3:
            conn=get_db(); cur=conn.cursor(); cur.execute("DELETE FROM interviews WHERE id=%s AND user_id=%s",(p[2],u["id"])); conn.commit(); conn.close(); return self.send_json(200,{"ok":True})
        return self.send_json(404,{"ok":False,"error":"not found"})
    def save_interview(self,u,b,iid=None):
        ts=now_dt(); iid=iid or new_id(); is_new="id" not in b or not b.get("id")
        conn=get_db(); cur=conn.cursor()
        vals=(iid,u["id"],b.get("company","未填写公司"),b.get("position","未填写岗位"),b.get("interview_date") or None,b.get("round_name",""),b.get("interview_type",""),b.get("result_status","进行中"),int(b.get("overall_score") or 0),b.get("jd_text",""),b.get("raw_notes",""),ts,ts)
        cur.execute("""INSERT INTO interviews(id,user_id,company,position,interview_date,round_name,interview_type,result_status,overall_score,jd_text,raw_notes,created_at,updated_at)
          VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
          ON DUPLICATE KEY UPDATE company=VALUES(company),position=VALUES(position),interview_date=VALUES(interview_date),round_name=VALUES(round_name),interview_type=VALUES(interview_type),result_status=VALUES(result_status),overall_score=VALUES(overall_score),jd_text=VALUES(jd_text),raw_notes=VALUES(raw_notes),updated_at=VALUES(updated_at)""", vals)
        cur.execute("DELETE FROM interview_questions WHERE interview_id=%s AND user_id=%s",(iid,u["id"]))
        qs=b.get("questions") or []
        if not qs: qs=[{"question":q,"answer":""} for q in split_questions(b.get("raw_notes",""))]
        for idx,q in enumerate(qs[:40]):
            question=(q.get("question") or "").strip()
            if not question: continue
            answer=q.get("answer","")
            cur.execute("INSERT INTO interview_questions(id,interview_id,user_id,question,answer,optimized_answer,category,score,order_index,created_at,updated_at) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        (new_id(),iid,u["id"],question,answer,q.get("optimized_answer") or improve_answer(question,answer),q.get("category") or category_for(question),int(q.get("score") or 0),idx,ts,ts))
        conn.commit(); conn.close(); return self.send_json(200,{"ok":True,"id":iid,"created":is_new})
    def analyze_interview(self,u,iid):
        conn=get_db(); cur=conn.cursor(); cur.execute("SELECT * FROM interviews WHERE id=%s AND user_id=%s",(iid,u["id"])); it=cur.fetchone()
        if not it: conn.close(); return self.send_json(404,{"ok":False,"error":"not found"})
        cur.execute("SELECT * FROM interview_questions WHERE interview_id=%s AND user_id=%s ORDER BY order_index",(iid,u["id"])); qs=cur.fetchall()
        result=heuristic_analysis(it["company"],it["position"],it.get("jd_text") or "",it.get("raw_notes") or "",qs)
        for q in qs:
            opt=improve_answer(q["question"], q.get("answer") or "")
            cur.execute("UPDATE interview_questions SET optimized_answer=%s, category=%s, updated_at=%s WHERE id=%s",(opt, category_for(q["question"]), now_dt(), q["id"]))
        cur.execute("UPDATE interviews SET optimized_summary=%s,strengths=%s,weaknesses=%s,follow_up_plan=%s,keywords_json=%s,overall_score=%s,updated_at=%s WHERE id=%s AND user_id=%s",
                    (result["summary"],result["strengths"],result["weaknesses"],result["plan"],json.dumps(result["keywords"],ensure_ascii=False),result["score"],now_dt(),iid,u["id"]))
        conn.commit(); conn.close(); return self.send_json(200,{"ok":True,"analysis":result})

def main():
    init_mysql(); print(f"Interview Summary listening on 0.0.0.0:{PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
if __name__ == "__main__": main()
