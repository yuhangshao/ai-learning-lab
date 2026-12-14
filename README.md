# ai-learning-lab

AI 应用开发学习仓库。目标：用可运行、可演示、有 Git 记录的代码，积累求职项目。

## 环境

- Python 3.14（`py -3.14 --version` 验证；本机 `python` 被 Microsoft Store 别名占用，见下方坑 1）
- Git 2.47
- 建议目录：仓库放独立路径，不要混在其它项目里

## 快速开始（第 1 周）

```powershell
# 1. 进入仓库目录
cd E:\HarnessProject\ai-learning-lab

# 2. 激活虚拟环境（已提前创建好）
.\.venv\Scripts\Activate.ps1

# 3. 配置密钥：复制示例文件，填自己的 key
Copy-Item .env.example .env
notepad .env

# 4. 跑起来
python -m src.chat_cli
```

如需从零重建环境：

```powershell
py -3.14 -m venv .venv          # 注意用 py，不要用 python（坑 1）
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 目录结构

```
ai-learning-lab/
├── .env.example        # 配置模板（真实 .env 不进 Git）
├── .gitignore
├── requirements.txt
├── README.md
└── src/
    ├── __init__.py
    └── chat_cli.py     # 多轮对话 + 流式 + 重试 + 日志
```

## 第一周任务清单

| 天 | 任务 | 验收 |
|---|---|---|
| D1 | `git init`、首次 commit、推到 GitHub 私有仓库 | 远端能看到文件 |
| D2 | 练 `branch / switch / merge`，制造并解决一次冲突 | 能复述冲突解决过程 |
| D3 | 建 `.venv`，`pip freeze > requirements.lock` | 新开终端能复现环境 |
| D4 | 通读 `src/chat_cli.py`，按注释理解每个函数职责 | 能说出「为什么重试只重试部分异常」 |
| D5 | 申请 API key，配好 `.env`，跑通第一条对话 | 终端有流式输出 + usage 日志 |
| D6 | 改 `temperature` 对比效果；问一个需要多轮上下文的问题 | 能解释 temperature 的影响 |
| D7 | 更新本 README，推最后一条 commit | 本周至少 5 次 commit |

## Git 常用命令（本周必须形成肌肉记忆）

```powershell
git status                      # 看当前状态，最常用
git add .                       # 暂存（或 git add -A）
git commit -m "feat: 初始化对话 CLI"
git push origin main
git pull origin main
git branch feature/logging      # 新建分支
git switch feature/logging      # 切分支
git merge feature/logging       # 合并（先切回 main 再 merge）
git log --oneline -10           # 看历史
```

## 常见坑

1. **`python` 命令报 9009 / 没反应**：本机 PATH 里 `C:\Users\86152\AppData\Local\Microsoft\WindowsApps\python.exe` 在 `C:\Python314` 前面，它只是个商店别名。解决三选一：
   - 用 `py -3.14 ...` 代替 `python ...`；
   - 激活虚拟环境后（`.venv\Scripts` 会排到最前）再用 `python`；
   - 设置 → 应用 → 高级应用设置 → 应用执行别名，关掉 `python.exe` / `python3.exe`。
2. **密钥写进代码**：绝对禁止。用 `.env` + `.gitignore`，如果已经提交过，`git rm --cached .env` 并去平台吊销 key。
3. **`python -m src.chat_cli` 报 ModuleNotFoundError**：确认在仓库根目录执行，且 `src/__init__.py` 存在。
4. **Python 3.14 装包失败**：先 `pip install -U pip`；个别包没有 3.14 wheel 时，临时降到 3.12 的虚拟环境。
5. **中文日志乱码**：控制台执行 `chcp 65001`，或设置 `$env:PYTHONUTF8=1`。
6. **流式输出不显示**：检查是否 `print(..., flush=True)`；Windows 终端一般没问题。
7. **重试把鉴权错误也重试了**：这就是本仓库把 `AuthenticationError` 单独处理的原因——可重试错误（限流/超时/网络）和不可重试错误（密钥）必须分开。

## 学习记录

- [ ] 第 1 周：环境与 Git 打通，第一条 LLM 对话
- [ ] 第 2 周：Python 工程化改造
- [ ] 第 3 周：完成本仓库对话 CLI 的完整版
- [ ] 第 4 周：手写 Agent Loop
