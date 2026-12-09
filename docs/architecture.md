# 架构

本仓库是一个 **Host-only DSH 插件**：只在 Host 侧注册模型工具，没有客户端界面。工具背后是一个零第三方依赖的 Python 包，直接读写 EndNote 2025 的本地 SQLite 库。

## 组件

| 层 | 文件 | 职责 |
| --- | --- | --- |
| Host 入口 | `index.js` | `inject: ['tools']`，向 `ctx.tools.register` 注册 8 个 `endnote_*` 工具；仅做参数校验与 spawn 桥调用 |
| 桥 | `bridge.py` | Node ↔ Python 的唯一接缝：stdin 收 `{command, args}`，stdout 末行回 `{ok, data}` / `{ok, error, type}` |
| 库层 | `endnote/` | 纯 Python 包：`config` 路径解析、`db` 只读连接、`refs` 检索、`groups` 分组成员 BLOB、`tx` 双库事务、`sync` 一致性、`importer`/`attach`/`enhance` 写操作、`doctor` 体检 |
| 开发 CLI | `cli/` | 与人交互的薄命令行，旧命令名保持兼容，全部支持 `--json`；不是插件运行路径 |
| 测试 | `tests/` | 离线 unittest：在临时目录合成 `.enl` + `sdb.eni`（含 10 个触发器），不碰真实库 |

## 数据流

```text
Agent 调用 endnote_search
  → index.js: 校验参数 → callBridge('search', ...)
  → spawn <python> bridge.py search  (stdin JSON, PYTHONUTF8=1, 超时 kill)
  → bridge.py 导入 endnote 包 → 只读连接 sdb.eni → refs.search()
  → stdout 末行 {ok:true, data:{...}} → index.js 解析 → 返回给模型
```

写工具（import / attach / cite / sync）除 `dry_run=true` 默认外，走同一条桥，只是目标命令改为写操作。

## 库模型

EndNote 2025 的库是 SQLite：

- `.enl`：主库，长期存储。
- `<主名>.Data/sdb/sdb.eni`：EndNote 运行期读写、检索脚本连接的副本。
- 两者结构相同；`refs` 上的 10 个触发器调用 EndNote 私有函数 `EN_MAKE_SORT_KEY`，因此写入必须遵循「备份 → 保存触发器 SQL → DROP 触发器 → 写数据 → 重建触发器 → 自检」。

**双库双写**：`endnote.tx.apply()` 对 `.enl` 与 `sdb.eni` 执行同一组逻辑操作，各自 `BEGIN IMMEDIATE`，失败回滚并从备份恢复；不是「写 .enl 再复制文件」（复制会静默抹掉用户在 EndNote 界面里只写进 sdb 的改动）。

## 安全模型

- **只读**用 `mode=ro&immutable=1` 打开 `sdb.eni`，EndNote 开着也能查，不建锁。
- **写入**先备份、事务提交、失败恢复；写前检测 EndNote 进程，运行中默认拒绝（`force` 可绕过，不建议）。
- **默认 dry-run**：所有写工具默认只返回计划，需显式 `dry_run=false` 才落库。
- **不推测 id**：记录 id 一律来自检索/分组结果，不按序号或标题猜。

## 配置解析

`endnote/config.py`：显式 `lib` 参数 → `ENDNOTE_LIB` 环境变量 → 仓库根 `config.json`（开发）→ 用户级 `~/.dsh-endnote.json`（安装版）→ 当前工作目录 `config.json`。`sdb.eni`、PDF 目录与备份路径都由主库路径派生。

## 打包与安装

- `package.json` 的 `dsh.bundle.patch` 指向 `cordis.patch.yml`；`files` 白名单决定安装代里复制哪些内容（`index.js`、`bridge.py`、`cordis.patch.yml`、`endnote/`、`locale/`、`icon.svg`、`README.md`、`LICENSE`、`CHANGELOG.md`）。
- Plugin Manager 安装的是**打包快照**，不是链接：改文件后必须 `remove_bundle` + `install_bundle`，并在 `package.json` 提升版本号。
- 文档（`docs/`）、开发 CLI（`cli/`）、测试（`tests/`）不随插件分发。

## 版本

仓库有两个独立版本号：

- **DSH 插件**（`package.json`）：面向 DSH 的 bundle 版本，当前 1.3.0。
- **Python 包**（`endnote/__init__.py`）：面向 CLI/脚本/测试的库版本，当前 2.0.0。

两者互不影响；插件打包时按 `files` 一并携带 Python 包。