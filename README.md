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

## 小红书笔记库

更新后重新运行 `python -m pip install -e .`。新建项目，在「内容发现」选择项目，导入有权使用的 Spider_XHS 笔记 .xlsx。首个工作表须含笔记id、标题、昵称，单次最多 5 MB、5000 条。支持标题、描述、昵称、标签检索和互动排序。缺失或非整数字段显示为横线。同一笔记可属于多个项目，重新导入会更新所有关联项目的当前数据。

仅本地导入，不下载媒体，不保存原链接参数，原文可能需要在小红书内查找。上游 README 标注禁止商业化，商业用途请先核实授权。

需要在线关键词搜索时，先单独克隆并安装 [Spider_XHS](https://github.com/reffel5251-max/Spider_XHS)，再只在启动当前服务的本地进程中配置：

```bash
export SPIDER_XHS_PATH=/absolute/path/to/Spider_XHS
export XHS_COOKIES='只在本机进程中临时使用的 Cookie'
uvicorn creator_research.api:app --reload
```

网页的「在线搜索并入库」会调用 `search_some_note`，最多请求 50 条，只保存标题、正文、作者、标签、互动指标和公开笔记链接。Cookie、短期 `xsec_token`、图片和视频不会写入数据库。没有这两个环境变量时，网页仍可使用 Excel 导入和本地检索。
