---
name: endnote
description: |
  EndNote 2025 文献库的本地检索与维护技能（v2.0，可导入 Python 包 + 薄 CLI，插件就绪）。
  只读检索：按标题、作者、年份、关键词、摘要找论文，返回条目信息与 PDF 绝对路径；EndNote 开着也能只读。
  库维护：批量导入（含 PDF 附件与分组）、给条目附加/替换 PDF、分组维护、主库与 sdb 副本比对与同步、
  OpenAlex / Crossref 元数据补全、Word 纯文本引用 [n] 转 EndNote 临时引用 {作者, 年份 #记录号}
  （支持从 Markdown 文献表按 DOI/标题自动建映射）、库健康检查与双库一致性校验。
  用户说"在 EndNote 里找某篇论文""查库里有没有 X""往库里导入论文""给某条挂 PDF""补全元数据"
  "Word 引用转 EndNote""检查 EndNote 库/引用"时使用。全部走本地 SQLite，不启动 EndNote 进程。
kind: tool
version: 2.0.0
---

# EndNote 文献库检索与维护（v2.0）

库是本地 SQLite 文件，所有操作不开 EndNote 界面。COM 自动化接口未注册，**不要尝试启动或操控 EndNote 进程**。

v2.0 结构（本仓库同时就是 DSH 插件源码根，`plugin/` 子目录已扁平化）：

```
package.json index.js bridge.py cordis.patch.yml icon.svg   插件入口与打包清单
endnote/                 可导入的纯 Python 包（零三方依赖、无 skill 根目录耦合）
  config.py db.py groups.py refs.py tx.py sync.py
  importer.py attach.py enrich.py citations.py doctor.py
scripts/                 薄 CLI，旧命令名与参数保持兼容，全部支持 --json
tests/                   离线 unittest（在临时副本上跑，不碰真实库）
  references/endnote-format.md   表结构、BLOB、触发器、实测写入经验
  docs/PLUGIN-READINESS.md       DSH 插件封装设计记录（含实测踩坑）
```

## 零之零、DSH 插件（在 DSH 会话里优先用这个）

已安装 `dsh-endnote-tools@1.2.1`。在 DSH 中直接调用工具即可，不必跑 CLI：

`endnote_status` → `endnote_search` / `endnote_detail` / `endnote_groups` → `endnote_import` / `endnote_attach` / `endnote_cite_docx` / `endnote_sync`

- 写操作默认 `dry_run=true`（先看计划），确认后再传 `dry_run=false`
- 插件安装是打包快照（按 `package.json` 的 `files` 复制），改过 Python 包后需 `plugin_manager` 先 `remove_bundle` 再 `install_bundle`
- 库路径：开发用仓库根 `config.json`（被 gitignore），安装版用用户级 `~/.dsh-endnote.json`
- 插件入口与桥接说明见仓库根 `README.md`，安装/升级与踩坑见 `docs/PLUGIN-READINESS.md` 末尾

## 零、库位置与配置解析

解析优先级（`endnote/config.py`）：`--lib` / 函数参数 → 环境变量 `ENDNOTE_LIB` → 仓库根 `config.json` → 用户级 `~/.dsh-endnote.json` → 当前工作目录 `config.json`。

```json
{ "lib": "<你的主库>.enl 的绝对路径" }
```

- `sdb.eni`、PDF 目录、备份都由 `lib` 派生（`<主名>.Data/...`），skill 目录内不含绝对路径，可整体迁移
- `config.example.json` 是模板；`endnote_doctor.py` 会打印"库配置来自哪里"
- 库换位置只改 config.json 一处，或临时 `--lib`

## 一、库结构与双库关系

| 项 | 位置（由 lib 派生） | 作用 |
|---|---|---|
| 主库 `.enl`（SQLite） | `lib` 指向的文件 | 长期存储；写入目标之一 |
| 运行时副本 | `<主名>.Data/sdb/sdb.eni` | EndNote 运行期读写的库；只读检索连它 |
| PDF 附件 | `<主名>.Data/PDF/<YYYYMMDDnn>/<文件>` | 附件实体，`file_res.file_path` 相对 `PDF/` |
| PDF 索引缓存 | `<主名>.Data/sdb/pdb.eni` | 只有 pdf_index 表，不用管 |

**v2.0 写入模型：双库双写（不是"写 .enl 再复制给 sdb"）**。用户日常在 EndNote 界面里的改动（建分组、拖成员）只落 sdb.eni，文件复制式同步会静默抹掉这些改动；`endnote.tx.apply()` 对两个库执行同一组逻辑操作，各自 BEGIN IMMEDIATE、先删触发器再写、写后重建触发器并自检。

`sdb.eni` 天然比 `.enl` 少几个"在线检索组"（EndNote 只把这类组存在 `.enl`，成员为空、rule 非 `TYPE;3`）；一致性判断与 `sync.compare` 已把它识别为预期差异，不算漂移。

## 二、CLI 总览（均在 `scripts/`，任意工作目录可用）

| 脚本 | 读写 | 用途 |
|---|---|---|
| `endnote_doctor.py` | 只读 | 健康检查：配置来源、双库计数/触发器/quick_check/一致性、PDF 覆盖、EndNote 是否运行、是否可写 |
| `endnote_search.py` | 只读 | 检索（list / search / detail，detail 含 PDF 绝对路径） |
| `enl_inspect.py` | 只读 | 库结构深诊断（表结构、分组 BLOB、单条全字段） |
| `enl_ops.py` | 只读或写 | stats / groups / missing / sync-sdb / enrich-dryrun / enrich-apply |
| `enl_import.py` | 写 | 批量导入（含 PDF 与分组），默认 dry-run |
| `enl_attach.py` | 写 | 给 refs.id 追加/替换 PDF，默认 dry-run |
| `docx_citations_to_endnote.py` | 写 Word | `[n]` 纯文本引用 → EndNote 临时引用；可 `--md-refs` 自动建映射 |

所有 CLI 支持 `--json`（机器可读、插件调用用）；新写库 CLI 默认 `--dry-run`，需显式打断才能写。

## 三、只读检索

```bash
python scripts/endnote_search.py list
python scripts/endnote_search.py search "protein corona"
python scripts/endnote_search.py search "Zhang" --field author --limit 5 --json
python scripts/endnote_search.py detail 295
```

`--field`：`title` / `author` / `year` / `keywords` / `abstract` / `all`（默认 all），大小写不敏感子串匹配。`detail` 返回全部非空字段与 `pdf_paths`。

检索策略：

- 用户线索通常能对上标题/作者；不确定放宽到 all。
- 命中多条按年份、标题判断，必要时各取 detail 看摘要。
- 中文查不到换英文术语。没命中就如实说库里没有，不编造、不联网找替身。
- skill 只负责找到文献与 PDF 路径；要读全文交给解析环节（MinerU 等）。

只读连接用 `sdb.eni` 的 `mode=ro&immutable=1` 快照：**EndNote 正开着这个库时也能读**（已实测：外部进程持有 EXCLUSIVE 锁时读取仍正常）。

## 四、写入模型与安全机制（做写操作前必读）

`endnote.tx.apply(lib, work, backup_suffix=..., force=...)` 的步骤：

1. 检测 EndNote 进程（运行中默认拒绝）
2. 备份 `.enl` 与 `sdb.eni`（唯一文件名，含时间戳）
3. `.enl`：BEGIN IMMEDIATE → 保存并 DROP 全部 10 个触发器 → `work(con)` → 重建触发器 → COMMIT
4. 对 `sdb.eni` 执行同一 `work`
5. 自检：双库 refs/file_res 计数一致、两边 10 个触发器、quick_check=ok；分组差异仅允许"仅存在于 .enl 的在线检索组"
6. 任何一步失败：用备份还原两个库并清理 journal，抛 `WriteError`

为什么必须 DROP/重建触发器：`refs` 上的触发器调用 EndNote 私有函数 `EN_MAKE_SORT_KEY`，Python 里执行会报错；`work` 里还要手工维护 `refs_ord` / `ref_props` / `ret_watch` / `tag_members` / `file_res` / `sqlite_sequence`。

**EndNote 打开时能不能跑？**（用户高频问题，实测结论）

- 只读（检索、detail、groups、stats、Word 引用 dry-run）：**能**，immutable 快照不受 EndNote 文件锁影响
- 写库：**会被拦**。包先查 `tasklist` 发现 ENDNOTE.EXE 就拒绝；即使 `--force` 绕过进程检测，SQLite 层的 `database is locked` 仍会失败（已用 EXCLUSIVE 锁模拟验证）
- 结论：写库前请让用户关闭 EndNote；写完后让用户在 EndNote 里重新打开该库刷新缓存。不要用 `--force` 硬写运行中的库

## 五、诊断

```bash
python scripts/endnote_doctor.py                 # 是否可写、双库是否一致、PDF 覆盖、警告
python scripts/endnote_doctor.py --json
python scripts/enl_ops.py stats                  # enl/sdb 计数、triggers、quick_check
python scripts/enl_ops.py groups --json          # 分组 id/名/成员数（含 members）
python scripts/enl_ops.py missing                # DOI 与字段缺失统计
python scripts/enl_inspect.py --ref-id 300       # 单条全字段与关联表行
python scripts/enl_inspect.py --group-id 9       # 解包分组成员 id
```

诊断先于修复：`doctor` 报"双库一致: 否"时先看差在哪（refs / groups / file_res），再用 `sync-sdb --dry-run` 看计划，**把差异方向报给用户确认**再执行。

## 六、导入新文献

papers.json（数组；`authors`/`year`/`title` 必填，作者 `Last, First`；`pdf` 可相对 `--pdf-dir`）：

```bash
python scripts/enl_import.py --papers papers.json --pdf-dir ./pdfs --group-name "Machine Learning" --dry-run
python scripts/enl_import.py --papers papers.json --pdf-dir ./pdfs --group-name "Machine Learning"
```

自动：按 DOI（`ret_watch.clean_doi`）/ 归一化标题查重（默认跳过重复）→ 分配 `max(id)+1` → 插入 refs 及全部关联表 → PDF 复制到 `PDF/YYYYMMDDnn/` 并写 file_res → 新 id 并入分组 → 双库双写 → 打印写后计数与分组成员数。

`--group <id>` 或 `--group-name <名>` 二选一；`--no-skip-duplicates` 关闭查重；`--force` 见第四节（不推荐）。

## 七、给已有条目附加 PDF

```bash
python scripts/enl_attach.py --id 295 --pdf "<PDF>" --dry-run     # 预览
python scripts/enl_attach.py --id 295 --pdf "<PDF>"              # 追加为额外附件
python scripts/enl_attach.py --id 295 --pdf "<PDF>" --replace     # 只保留这一份
```

v2.0 修正了旧版的破坏性行为：默认**追加**一条 `file_res`（`file_pos` 递增），不再把该条所有附件行覆盖成同一路径；`--replace` 才删除其余附件行。PDF 先复制后写库，写库失败会清理已复制文件。

## 八、双库比对与同步

```bash
python scripts/enl_ops.py sync-sdb --dry-run                 # 差异预览
python scripts/enl_ops.py sync-sdb --direction enl2sdb       # 备份后整体复制
python scripts/enl_ops.py sync-sdb --direction sdb2enl       # 反向（EndNote 界面改动多时）
```

`sync.compare` 比对：refs 集合 + 内容摘要（author/year/title/volume/... 的 hash）、groups（排除预期在线组）、file_res 行、计数、mtime。`sync-sdb` 仍是文件复制式的应急修复；**常规写入不要用它代替 tx 双写**。

## 九、元数据补全

有 DOI 走 OpenAlex，失败回退 Crossref；无 DOI 用标题匹配（归一化相似度 ≥ 0.92 且年份差 ≤ 1）。只填空字段不覆盖已有值；低置信度只进报告不写库。

```bash
python scripts/enl_ops.py enrich-dryrun --report enrich_preview.csv
python scripts/enl_ops.py enrich-apply --from-report enrich_preview.csv
```

`enrich-apply` 用 tx 双写，写完让用户重开 EndNote 生效。

## 十、Word 纯文本引用 → EndNote 临时引用

论文从 Markdown 迁移、正文是 `[n]` / `[1-3]` / `[1,5]` 纯文本时，EndNote 插件不识别，需转成临时引用：

```
{Author, Year #RecID}                        单条
{Author1, Year1 #ID1; Author2, Year2 #ID2}   多条：**同一对花括号内**分号分隔
```

```bash
# 预览（不写 Word）——自动从 Markdown 文献表建映射
python scripts/docx_citations_to_endnote.py --paper 论文.docx --md-refs md/12_References.md --dry-run
# 确认后写入（自动备份 .bak.endnote-时间戳）
python scripts/docx_citations_to_endnote.py --paper 论文.docx --md-refs md/12_References.md
# 也支持手工映射：--map refmap.json（{"1": {"id": 343, "title": "..."}, ...}）
```

映射匹配优先级：DOI 精确匹配 → 标题整串出现在 md 条目中（短标题 ≥8 字符）→ 年份消歧 → 第一作者消歧 → 同一论文的重复记录任选一条并标 `duplicate_ids`。仍不唯一才报未匹配，不猜。

转换规则：只改 `REFERENCES` 标题之前的正文；`word/document.xml` 里按 `<w:t>` 最小字符串替换（不重序列化 XML）；检测"引用被 Word 拆到多个 run"并告警；写前检测 Word 占用；写完报告残余方括号数。

写完后让用户在 Word 的 EndNote 选项卡点 **Update Citations and Bibliography**，临时引用即变成正式域并统一编号。文末手写文献列表默认保留；要 EndNote 接管生成需用户明确确认。

## 十一、测试与开发

```bash
python -m unittest discover -s tests        # 离线、合成库；不需要 EndNote
```

测试在临时目录合成 `.enl` + `sdb.eni`（含 10 个触发器）跑全部写入路径，**任何测试都不要指向真实库**。改包后至少跑：

1. `python -m unittest discover -s tests`
2. 在真实库的临时副本上 `endnote_doctor.py --lib <副本>`、`enl_import.py --dry-run`、一次真实导入 + `doctor` 复验
3. 涉及 Word 的改动，用真实论文 docx 副本做 `citations --dry-run`，核对"替换处数 / 残余方括号"

## 十二、DSH 插件（已落地）

本仓库即 Host-only bundle 源码根：`index.js` 用 spawn 桥调 `bridge.py`（stdin JSON、`PYTHONUTF8=1`、超时 kill、stdout 末行信封），注册 8 个工具（status/search/detail/groups/import/attach/citations/sync）；`package.json` 的 `files` 决定安装时打包哪些内容，`cordis.patch.yml` 负责插入 Host 配置。安装/升级：`plugin_manager install_bundle` 指向本仓库根，**改文件后必须 `remove_bundle` 再 `install_bundle`**。设计要求与实测踩坑见 `docs/PLUGIN-READINESS.md`。

## 十三、安全约定（必须遵守）

- 写入一律走 tx 双写（或封装的 CLI）；不要只改 `.enl` 不同步，也不要"改完再复制"
- 写前自动备份；不覆盖原库、不删除备份
- 不启动/关闭 EndNote 进程；写库前让用户关闭 EndNote，写后让用户重开库刷新
- 正式写入前先 dry-run / 预览，把变更摘要（id、字段、原值、新值、来源）给用户确认；分支选择（保留哪条重复、是否覆盖元数据）暂停询问
- 双库不一致时先报差异方向，不要直接 `sync-sdb` 覆盖
- 库路径只从 config.json / `ENDNOTE_LIB` / `--lib` 解析，不猜路径
- 输出中间产物（CSV 报告、refmap.json、备份清单）作为证据，结论给量化数字（总数、命中数、差异数）
