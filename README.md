# 面试总结优化台

一个给求职面试复盘用的全栈网页：

- 前端：深色生产级 UI，适合快速记录公司、岗位、JD、面试问题、原始回答。
- 后端：Python `http.server` REST API。
- 数据库：复用腾讯云服务器已有 MySQL（默认库 `learning_tracker`），使用独立表名前缀 `interview_*`，不会覆盖学习系统数据。
- 分析：保存后可一键生成匹配度评分、关键词、优势、短板、下一步行动、每题优化回答。
- 部署：Push 到 GitHub `main` 后，GitHub Actions 构建 GHCR 镜像并部署到腾讯云。

## 本地运行

```bash
pip install pymysql
MYSQL_HOST=127.0.0.1 MYSQL_DB=learning_tracker MYSQL_USER=lt_user MYSQL_PASS=xxx \
ADMIN_USERNAME=admin@cpaas.io ADMIN_PASSWORD=xxx PORT=8030 \
python3 server/server.py
```

访问：`http://127.0.0.1:8030/`

## API

- `POST /api/auth/register`
- `POST /api/auth/login`
- `GET /api/interviews`
- `POST /api/interviews`
- `GET /api/interviews/:id`
- `PUT /api/interviews/:id`
- `DELETE /api/interviews/:id`
- `POST /api/interviews/:id/analyze`

## 数据表

- `interview_users`
- `interview_tokens`
- `interviews`
- `interview_questions`

## 部署

- GitHub repo: `yt-huang/interview-summary`
- Image: `ghcr.io/yt-huang/interview-summary:latest`
- Server dir: `/opt/interview-summary`
- Public port: `8030`
- URL: `http://106.54.242.3:8030/`

需要仓库 secrets：

- `SERVER_HOST`
- `SERVER_USER`
- `SERVER_SSH_KEY`
