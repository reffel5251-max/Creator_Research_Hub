# Creator Research Hub

面向个人自媒体市场调研的本地管理平台。第一阶段提供统一项目骨架、平台接入登记、轻量数据库与健康检查。内容采集适配器将在后续阶段逐个平台接入。

## 快速开始

需要 Python 3.9 或更新版本。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
uvicorn creator_research.api:app --reload
```

打开 <http://127.0.0.1:8000/docs> 查看本地 API 文档。当前骨架不连接平台、不采集内容。

打开 <http://127.0.0.1:8000/> 查看平台管理首页。

## 当前能力

- 平台目录查询，可查看平台接入状态和规划能力
- 平台连接状态登记（只保存状态和本地备注，不保存凭据）
- SQLite 数据库初始化，包含调研项目、作者和内容的统一占位模型
- 调研项目创建和查询
- API 健康检查

开发验证可安装 `.[dev]` 并运行 `python -m pytest`。

项目阶段记录见 [`docs/PROJECT_LOG.md`](docs/PROJECT_LOG.md)。
