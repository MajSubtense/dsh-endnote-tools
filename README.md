# dsh-endnote-tools

给 **DSH（DeepSeek Harness）Agent** 用的 EndNote 2025 文献库工具插件。Agent 在任务中需要查库、读记录、导入论文、挂 PDF、核对 Word 引用时会**自行调用**这些工具，不需要用户手动操作。

这是一个 **Host-only bundle**：没有客户端界面，只在 Host 侧注册模型工具（`endnote_*`）。

- 要求 DSH `^0.2.3-alpha.3`
- Python 3.10+（实测 3.13），零第三方依赖
- 目标库：EndNote 2025 的 `.enl` 主库与同名 `.Data/sdb/sdb.eni` 副本（Windows 实测）

## 提供的工具

| 工具 | 作用 | 读写 |
| --- | --- | --- |
| `endnote_status` | 库路径、双库计数、EndNote 是否在运行、当前能否写、告警 | 读 |
| `endnote_search` | 按标题/作者/年份/关键词/摘要检索 | 读 |
| `endnote_detail` | 单条记录全字段 + 摘要 + DOI/PMID + PDF 附件路径 | 读 |
| `endnote_groups` | 列出分组及成员数；按 id/名称解析某分组成员 | 读 |
| `endnote_import` | 导入文献（可带 PDF、可入组），DOI/标题查重，默认 dry-run | 写 |
| `endnote_attach` | 给记录追加 PDF 附件（`replace=true` 覆盖首条），默认 dry-run | 写 |
| `endnote_cite_docx` | 用 Markdown 文献表建映射，把 docx 正文 `[n]` 转成 EndNote 临时引用，默认 dry-run | 写 |
| `endnote_sync` | 比较 / 同步 `.enl` 主库与 `sdb.eni` 副本，默认只比较、写操作 dry-run | 读写 |

工具返回结构化 JSON；错误以 `{"ok": false, "error": ...}` 信封返回，便于 Agent 判断。

## 安装

1. 克隆仓库或下载源码目录。
2. 配置文献库路径（三选一，优先推荐用户级配置）：

   ```json
   // %USERPROFILE%\.dsh-endnote.json   （Windows；类 Unix 为 ~/.dsh-endnote.json）
   { "lib": "D:/data/EndNote/MyLibrary.enl" }
   ```

   也可用环境变量 `ENDNOTE_LIB`，或在调用任一工具时显式传 `lib` 参数。

3. 在 DSH 中安装本地 bundle：

   ```text
   plugin_manager install_bundle  target = <本仓库目录>
   ```

   `application` 返回 `applied` 即已生效，工具会出现在组合了该插件的 Agent 里。

4. Python 解释器：默认按 `ENDNOTE_PYTHON` → `python` → `python3` 查找；若本机不是这些命令，请设置 `ENDNOTE_PYTHON` 为解释器绝对路径。

5. 升级：**必须先 `remove_bundle` 再 `install_bundle`**（Plugin Manager 安装的是打包快照，`set_plugin enabled:true` 不会重新打包），并同时提升 `package.json` 的 `version`。

## 环境变量

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `ENDNOTE_LIB` | 用户级 `~/.dsh-endnote.json` | EndNote 主库 `.enl` 绝对路径 |
| `ENDNOTE_PYTHON` | 自动查找 `python` / `python3` | 运行 `bridge.py` 的 Python 解释器 |
| `ENDNOTE_HOME` | 插件包目录（自带 `endnote/`） | 含 `endnote` 包的目录；开发时可指向仓库根。旧名 `ENDNOTE_SKILL_DIR` 仍兼容 |
| `ENDNOTE_DEBUG` | 未设置 | 设为 `1` 时错误信封附带 traceback |

## 首次使用

先在会话里调用 `endnote_status`，确认库路径、双库计数、EndNote 进程或写入锁状态，再进行检索或写入。

## 安全语义

- **只读随时可用**：读连接使用 SQLite `mode=ro&immutable=1` 快照，EndNote 打开时也能读，不建锁、不碰 `-wal`/`-journal`。
- **写入先备份**：写操作走事务层，`.enl` 与 `sdb.eni` 双库同事务提交，失败自动从备份恢复；写前检测 EndNote 进程，运行中默认拒绝（`force` 可绕过，不建议）。
- **默认 dry-run**：导入、附件、引用转换、同步的写操作都默认只出计划；确认后显式传 `dry_run=false`。
- **不做推测**：记录 id 一律来自 `endnote_search`/`endnote_groups` 的返回，不按序号或标题猜。

## 配置解析优先级

`endnote/config.py`：显式 `lib` 参数 → `ENDNOTE_LIB` 环境变量 → 仓库根 `config.json`（开发用，已被 `.gitignore` 排除）→ 用户级 `~/.dsh-endnote.json`（安装版插件用这个）→ 当前工作目录 `config.json`。

`sdb.eni`、PDF 目录与备份路径都由主库路径派生，不需要单独配置。

## 目录结构

```text
dsh-endnote-tools/
├─ package.json            # DSH bundle manifest（name / files / dsh.bundle.patch）
├─ cordis.patch.yml        # 把插件插入 Host 配置
├─ index.js                # Host 入口：注册 8 个 endnote_* 工具
├─ bridge.py               # Node ↔ Python 桥：单次 stdin/stdout JSON
├─ icon.svg                # 插件图标
├─ locale/                 # 插件管理器展示文案（en / zh）
├─ endnote/                # 纯 Python 包（零三方依赖）
├─ cli/                    # 薄 CLI（旧命令兼容，全部支持 --json）
├─ config.example.json     # 库路径配置模板
├─ tests/                  # 离线 unittest（合成库，不碰真实库）
├─ docs/                   # 文档（见下）
├─ LICENSE                 # MIT
└─ CHANGELOG.md            # 版本记录
```

## 文档

- [docs/USAGE.md](docs/USAGE.md)：工具与 CLI 使用说明、检索/导入/附件/引用转换流程
- [docs/architecture.md](docs/architecture.md)：组件划分、数据流、库模型、事务与安全模型
- [docs/endnote-format.md](docs/endnote-format.md)：`.enl` / `sdb.eni` 表结构、BLOB、触发器与写入经验
- [docs/design-history.md](docs/design-history.md)：插件化设计过程与实测踩坑（历史记录）

## 开发与测试

```bash
python -m unittest discover -s tests   # 离线；合成 .enl + sdb.eni，含触发器
python -m compileall endnote cli
node --check index.js
```

测试与 CLI 都不需要启动 EndNote；任何测试都不要指向真实库。改 Python 包后，插件按 `package.json` 的 `files` 打包，重新安装即可生效。

本仓库有两个独立版本号：DSH 插件版本（`package.json`，当前 1.3.1）与内部 Python 包版本（`endnote/__init__.py`，当前 2.0.0），插件打包时一并将 Python 包带走。

## 已知限制

- 同一路径的重复记录（同 DOI / 同标题的两条）不会自动合并；`endnote_cite_docx` 会返回 `ambiguous_numbers` 提示。
- 附件按 `file_pos` 追加，旧附件记录不会自动清理。
- 需要 EndNote 内部重建的操作（如 Word 的 `Update Citations and Bibliography`）仍需在 Word/EndNote 界面完成；本插件只改数据与临时引用。

## 许可证

[MIT](LICENSE)
