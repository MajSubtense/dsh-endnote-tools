# Changelog

## 1.4.3 — 2026-12-09

- 修复配置页显示 `title/intro/unavailable` 等原始 key：客户端 half 不再依赖 locale 命名空间，按浏览器语言直接选字典。
- 修复 `unavailable`：Host 启动时 `webServer` 可能尚未就绪，改为轮询等待服务可注册后再挂载 `/dsh-endnote-tools/config` 路由。
- 客户端读取配置加了重试，路由就绪前的打开也能在稍后自动显示表单与当前生效路径。

## 1.4.2 — 2026-12-09

- DSH 设置/插件页里可配置 EndNote 主库路径：Host 声明 `Config`（`lib` 字段），客户端注册 `plugins.row.config`（插件行「配置」页）与 `settings.section`（设置页 EndNote 分区）。
- 保存优先走 Host 表单 `form.mutate`（`configEditor.edit` 持久化到 profile 行）；表单不可用时回退到插件自有路由 `GET/POST /dsh-endnote-tools/config`（校验 `.enl` 存在，写入 `~/.dsh-endnote.json`）。
- `apply(ctx, config)` 把 `config.lib` 注入桥接进程环境变量 `ENDNOTE_LIB`，设置后即时生效。

## 1.3.1 — 2026-12-09

- 去掉 skill 时代遗留命名：环境变量 `ENDNOTE_SKILL_DIR` → `ENDNOTE_HOME`（旧名保留兼容），内部常量 `SKILL_ROOT`/`SKILL_DIR` → `REPO_ROOT`/`PACKAGE_ROOT`。
- 文档与代码注释中的“skill 根目录”统一为“仓库根 / 插件目录”。

## 1.3.0 — 2026-12-09

- 仓库结构整理为「插件根 + Python 包 + 文档 + CLI + 测试」：`scripts/` → `cli/`，`references/` 并入 `docs/`，`docs/PLUGIN-READINESS.md` → `docs/design-history.md`。
- 移除根目录 `SKILL.md`：插件化后不再作为 skill 分发，内容整理为 `docs/USAGE.md`（不进入插件包）。
- `package.json` 补齐 DSH 插件惯例字段：`keywords`、`homepage`、`bugs`、`publishConfig`，`exports` 显式导出 `./package.json` 与 `./cordis.patch.yml`。
- 新增 `docs/architecture.md`、`CHANGELOG.md`、`LICENSE`。

## 1.2.1 — 2026-12-09

- `endnote_doctor` / `doctor.status()` 正确报告库配置来源（工具参数 / 环境变量 / 仓库 config.json / 用户级 `~/.dsh-endnote.json`）。
- 用户级配置文件 `~/.dsh-endnote.json` 作为安装版插件的默认库路径来源。

## 1.2.0 — 2026-12-09

- 包名 `@local/dsh-endnote-tools` → `dsh-endnote-tools`，版本进入 1.2.x。
- 原 `plugin/` 子目录扁平化到仓库根，仓库本身就是 DSH bundle。
- 去掉 vendored Python 包副本与含私人路径的 `plugin/config.json`；`index.js` 不再硬编码解释器路径。
- 增加 MIT `LICENSE`、`.gitignore`、`.gitattributes`（统一 LF）。

## 2.0.0 — 2026-12-09（Python 包 `endnote/`）

- 纯 Python 包重构：`config` / `db` / `groups` / `refs` / `tx` / `sync` / `importer` / `attach` / `enrich` / `citations` / `doctor`，零第三方依赖。
- 双库双写事务层、只读 immutable 连接、写前 EndNote 进程检测；23 项离线 unittest。
- `cli/` 薄 CLI 全量支持 `--json`，旧命令名与参数兼容。

## 1.1.0 — 2026-12-09

- 首个 Host-only DSH 插件版本：`index.js` + `bridge.py` 桥，注册 status/search/detail/groups/import/attach/citations/sync 8 个工具。
- 修复打包快照漏 `endnote/` 导致的 `ModuleNotFoundError`。
