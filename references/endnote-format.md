# EndNote .enl 格式参考

## 文件布局

```
X.enl                        主库（SQLite 3），名字任意，由 config.json 的 lib 指定
X.Data/
  sdb/
    sdb.eni                  程序实际读写的同构 SQLite 副本
    pdb.eni                  PDF 全文索引缓存（只含 pdf_index 表）
  PDF/
    <随机目录名>/<文件名>.pdf
  styles/                    （可选）
```

- `.Data` 目录名必须与 `.enl` 主名完全一致，否则 EndNote 提示“没有关联”。
- `.enl` 与 `sdb.eni` 的表/索引/触发器结构完全一致；内容必须同步。只改其中一个会导致记录数、分组、附件显示不一致。

## 连接与 collation

```python
import _config
lib = _config.load_lib()            # 从 skill 根目录 config.json 读主库路径
con = _config.connect(lib)           # 只读连接（mode=ro），已注册 collation
```

写入时用 `_config.connect(lib, readonly=False)`。库路径不要写死，一律走 config.json 或 `--lib` 参数。

## 表清单（18 张）

`refs`, `sqlite_sequence`, `misc`, `groups`, `tag_groups`, `tag_members`, FTS 表 `tag_members_data/_idx/_content/_docsize/_config`, `file_res`, `ref_props`, `ret_watch`, `terms`, `jterms`, `refs_ord`, `csort`。

索引 15 个，触发器 10 个（全部挂在 `refs` 的 INSERT/UPDATE/DELETE 上）。

## refs 表常用字段（共 64 列）

| EndNote 字段 | SQLite 列 | 说明 |
|---|---|---|
| Reference Type | `reference_type` | 数字编码 |
| Author | `author` | 多个作者换行分隔，`Last, First` |
| Year | `year` | 文本 |
| Title | `title` | |
| Journal / Secondary Title | `secondary_title` | |
| Volume | `volume` | |
| Issue / Number | `number` | |
| Pages | `pages` | `start-end` |
| Publisher | `publisher` | |
| Keywords | `keywords` | 分号或换行分隔 |
| Abstract | `abstract` | |
| URL | `url` | |
| Language | `language` | |
| Notes | `notes` | |
| ISBN/ISSN | `isbn` | |
| Accession Number | `accession_number` | |

**DOI 和 PMID 不在 `refs` 表**，在 `ret_watch`：

```sql
SELECT refs_id, clean_doi, clean_pmid FROM ret_watch WHERE TRIM(clean_doi) <> '';
```

`ret_watch` 完整列：`refs_id`, `retwatch_status`, `clean_doi`, `clean_pmid`, `clean_version`, `retwatch_id`, `retwatch_reason`, `retwatch_url`。

## 附件 file_res

```sql
CREATE TABLE file_res (
  refs_id INTEGER NOT NULL,
  file_path TEXT NOT NULL DEFAULT "",
  file_type INTEGER NOT NULL,
  file_pos INTEGER NOT NULL
);
```

`file_path` 相对于 `X.Data/PDF/`，例如 `4114905758/2604.02268v1.pdf`。

## 分组 groups

```sql
CREATE TABLE groups(
  group_id INTEGER PRIMARY KEY,
  recs_stamp INTEGER UNSIGNED NOT NULL DEFAULT 0,
  spec BLOB NOT NULL DEFAULT "",
  members BLOB NOT NULL DEFAULT ""
);
```

`spec`：UTF-8 XML，`<name>` 组名，`<rule>TYPE;3</rule>` 表示手动组。

`members`：大端 uint32 版本(2) + 小端 uint32 数量 N + N 个小端 uint32 `refs.id`。

## 触发器

10 个触发器名：

```
refs__ref_props_AD / AI
refs__refs_ord_AD / AI / AU
refs__ret_watch_AD / AI
refs__tag_members_AD / AI
```

均调用 `EN_MAKE_SORT_KEY`，Python 环境缺失该函数。写入前 DROP，写入后按原 SQL 重建。写入时手动维护 `refs_ord`（`ro_id` = `refs.id`）、`ref_props`、`ret_watch`、`tag_members`、`file_res` 和 `sqlite_sequence`。

## 常见坑

1. **只改 `.enl` 不改 `sdb.eni`** → EndNote 仍显示旧记录/旧分组。
2. **库改名但没有同名 `.Data`** → 提示“没有关联”。
3. **直接重序列化 `document.xml` 式改法不适用于 `.enl`** → 必须走 SQLite。
4. **完整性检查告警**：`terms_term_index` / `jterms` 原库就有，是自定义 collation 导致，不是损坏。
5. **不要结束 EndNote 进程**；让用户自行关闭/打开库，避免锁文件或丢失未保存修改。

## 实测写入经验（来自成功导入与挂附件的脚本）

- `refs.author` 多作者的实际分隔符是 `\r`（`"\r".join(authors)`），不是 `\n`；读回时按 `\n` split 也能取到第一作者（凑巧成立）。
- `refs_ord` 排序键生成算法（`ro_key_2`）：每个作者取「姓大写 + 空格 + 名首字母缩写」，多作者间用三个空格连接，末尾补三个空格。`ro_key_3` 直接存年份。
- 插入新条目时 `ret_watch` 的取值：`retwatch_status=4`、`clean_version=1`、`clean_doi` 填 DOI、其余字段空串或 0。
- 插入 `tag_members`：`rowid` = `refs.id`，`tag_ids` 为空串。
- 新 `file_res` 行：`file_type=1`、`file_pos=0`，`file_path` 是相对 `Data/PDF/` 的路径。
- PDF 子目录命名习惯：`YYYYMMDDnn`（日期加两位序号，已存在则递增），如 `2026112401`。
- `ref_props.rec_stamp` 取当前最大值递增；`sqlite_sequence` 的 `refs` 行同步推进到新 max id。
- 有 DOI 时 `refs.url` 存 `https://doi.org/<doi>`，`electronic_resource_number` 存 DOI 本身。

## 元数据补全字段映射（OpenAlex）

| OpenAlex | EndNote |
|---|---|
| `display_name` | `title` |
| `authorships[].author.display_name` | `author`（转 `Last, First`，换行分隔） |
| `publication_year` | `year` |
| `primary_location.source.display_name` | `secondary_title` |
| `biblio.volume` | `volume` |
| `biblio.issue` | `number` |
| `biblio.first_page` + `biblio.last_page` | `pages` |
| `abstract_inverted_index` 重建 | `abstract` |
| `keywords[].display_name` / `topics[].display_name` | `keywords` |
| `doi`（去 `https://doi.org/`） | `ret_watch.clean_doi` |
| `primary_location.landing_page_url` / `doi` | `url` |
| `publisher` | `publisher` |

匹配规则：标题归一化为小写、去标点空白后，`difflib.SequenceMatcher` 相似度 ≥ 0.92，且年份差 ≤ 1；低于阈值只进报告不写库。

> AI生成

---

## v2.0 实测记录（2026-12，真实库副本验证）

### 双库双写的落地细节
- `.enl` 与 `sdb.eni` 各跑一次同样的 `work(con)`：`BEGIN IMMEDIATE` → 保存 10 个触发器 SQL 并 DROP → 业务写 → 按保存的 SQL 原样重建 → `COMMIT`。
- 两库计数校验只允许一种差异：**仅存在于 `.enl`、成员为空、spec 不含 `TYPE;3`** 的分组（在线检索组）。实测真实库为 enl=11 组 / sdb=7 组，属正常。
- 写入后 `quick_check=ok`、触发器数=10；任何自检失败都会复制备份还原两库并清 `-journal`。
- 备份命名：`<库文件>.bak.<suffix>-<YYYYmmdd-HHMMSS>[-n]`，同一秒多次写入自动加序号（v2.0 修复了旧版同秒覆盖备份的问题）。

### 实测环境（Windows，Python 3.13.12）
- 触发器 10 个，`journal_mode=delete`，`quick_check=ok`；`refs=128 / groups=11(enl) / file_res=79 / ret_watch=128 / refs_ord=128`。
- 真实库副本写入回归：导入 1 条 → refs 128→129、file_res 79→80，双库同步；再导入并 `--group 18` → NPR 成员 35→36；`enl_attach` 连续两次为同一条追加附件 → `file_pos` 0→1→2（旧版会覆盖成同一路径）。
- 只读在锁下可用：另一进程对 `sdb.eni` 持 `BEGIN EXCLUSIVE` 时，`mode=ro&immutable=1` 仍可正常读取全部分组与条目；直接写该库失败 `database is locked`。因此**EndNote 打开时只读可跑、写入必被拦**，包在 SQLite 之前还有 `tasklist` 进程检测。

### 已知库数据问题（真实库）
- 存在同标题重复记录：Vijgen 2025 蛋白冠 RF 论文同时有 `id=263` 与 `id=344`（内容相同）。引用映射遇到这种重复时取最小 id 并在结果里标 `duplicate_ids`，可在 EndNote 里手工合并其一。
- 128 条中 79 条有 PDF 附件（49 条无），属数据本身状态，不影响库一致性。

### 注意
- `PRAGMA integrity_check` 对 FTS 表（`terms_term_index` / `jterms`）的告警是 collation 差异假阳性。
- 外部改库后 EndNote 的内存缓存不会自动刷新：写库后请用户关闭并重新打开该库。
