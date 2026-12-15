# Creator Research Hub

面向个人自媒体市场调研的本地管理平台。当前提供调研项目管理、小红书笔记导入、本地检索，以及可选的 Spider_XHS 关键词在线搜索。

## 快速开始

需要 Python 3.9 或更新版本。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
uvicorn creator_research.api:app --reload
```

打开 <http://127.0.0.1:8000/docs> 查看本地 API 文档。小红书在线搜索为可选功能，需要单独配置 Spider_XHS 运行环境。

打开 <http://127.0.0.1:8000/> 查看平台管理首页。

## 当前能力

- 平台目录查询，可查看平台接入状态和规划能力
- 平台连接状态登记（只保存状态和本地备注，不保存凭据）
- SQLite 数据库初始化，包含调研项目、作者和内容的统一占位模型
- 调研项目创建和查询
- 小红书 Excel 导入、关键词检索、互动排序和项目归档
- 可选的 Spider_XHS 在线关键词搜索，结果可归档到项目
- API 健康检查

开发验证可安装 `.[dev]` 并运行 `python -m pytest`。

项目阶段记录见 [`docs/PROJECT_LOG.md`](docs/PROJECT_LOG.md)。

## 小红书笔记库

新建项目，在「内容发现」选择项目，导入有权使用的 Spider_XHS 笔记 `.xlsx`。首个工作表须含笔记id、标题、昵称，单次最多 5 MB、5000 条。支持标题、描述、昵称、标签检索和互动排序。缺失或非整数字段显示为横线。同一笔记可属于多个项目，重新导入会更新所有关联项目的当前数据。

仅本地导入，不下载媒体，不保存原链接参数，原文可能需要在小红书内查找。上游 README 标注禁止商业化，商业用途请先核实授权。

需要在线关键词搜索时，先单独克隆并安装 [Spider_XHS](https://github.com/reffel5251-max/Spider_XHS)。上游当前要求 Python 3.10+ 和 Node.js 20+，请在 Spider_XHS 目录建立独立运行环境：

```bash
cd /absolute/path/to/Spider_XHS
python3.10 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
npm install
```

在启动本项目的终端中配置上游路径、独立解释器路径和登录 Cookie：

```bash
export SPIDER_XHS_PATH=/absolute/path/to/Spider_XHS
export SPIDER_XHS_PYTHON=/absolute/path/to/Spider_XHS/.venv/bin/python
read -s "XHS_COOKIES?粘贴本机小红书 Cookie 后按 Enter: "
echo
export XHS_COOKIES
uvicorn creator_research.api:app --reload
```

网页的「在线搜索并入库」通过独立进程调用 Spider_XHS，最多请求 50 条，只保存标题、正文、作者、标签、互动指标和公开笔记链接。Cookie、短期 `xsec_token`、图片和视频不会写入数据库。未配置在线搜索时，网页仍可使用 Excel 导入和本地检索。

**使用限制提示**：Spider_XHS 上游 README 声明项目仅供学习交流并禁止商业化。你的账号规划包含后续商业变现，正式用于商业项目之前，请先核实上游授权和平台规则。本项目当前未使用真实账号或 Cookie 验证在线采集。
