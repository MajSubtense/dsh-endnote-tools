# EndNote Skill → DSH 插件：可行性与打包方案

> 目标读者：接下来要动手把这个 skill 做成可发布 DSH 插件的人。
> 本文只写方案与事实，不含任何已安装/已启用的插件产物。
> 结论先行：**可行，且属于 DSH 里成本最低的一类插件**——纯 Host 侧工具插件（`index.js` + `cordis.patch.yml`，无 Client、无构建链、无 npm 依赖），Python 全部走 `node:child_process`，现有脚本是纯标准库（`sqlite3`/`struct`/`urllib`/`zipfile`），发布时不必带虚拟环境。

---

## 0. 本机实测环境（写死在文档里的依据）

| 项 | 实测值 | 获取方式 |
|---|---|---|
| DSH 版本 | **0.2.3-alpha.3** | cordis_inspect（host）`Runtime.getVersion` |
| DSH 安装根 | `D:\apps\DSH Desktop\resources\app.asar\` | 会话运行时上下文 |
| Python | `python` → `python.exe`，Python 3.13.12 | `python --version` / `Get-Command python` |
| `py` 启动器 | **不在 PATH**（`py -3 --version` 无输出） | 同上 |
| EndNote 主库 | `<library>.enl`（由 `config.json` 的 `lib` 指定） | skill 根目录 `config.json` |
| Python 第三方依赖 | **无**（全部 `import` 均为标准库） | 已逐个核对 7 个脚本的 import |

`engines.dsh` 建议值：**`"^0.2.3-alpha.3"`**（下界=本机实测版本，上界 `<0.3.0`；升级 DSH 后重新冒烟再抬高下界）。

> **更新说明（2026-12-09）**：本文写于插件化设计阶段，文中部分路径仍是当时的 `plugin/...` 子目录方案。实际实现已**扁平化为仓库根**（`package.json` / `index.js` / `bridge.py` / `cordis.patch.yml` / `endnote/` 都在根目录），安装与使用以仓库根 `README.md` 为准；下文保留作为设计记录与实测踩坑。后续（1.3.0）又把 `SKILL.md` 移入 `docs/USAGE.md`（不随插件打包）、`scripts/` 改为 `cli/`、`references/` 并入 `docs/`。

---

## 1. 现状盘点：要包装进来的东西

### 1.1 现有 skill（`<repo-root>`）

```
<repo-root>\
├─ SKILL.md                 # frontmatter: name/description/version 1.1.0/kind: tool
├─ config.json              # {"lib": "<library>.enl"}
├─ config.example.json
├─ docs/endnote-format.md
└─ cli/
   ├─ _config.py                    # 定位 config.json、派生 sdb/PDF 路径、collation、分组 BLOB 编解码
   ├─ endnote_search.py             # 只读：list / search / detail（唯一已经输出 JSON 的脚本）
   ├─ enl_inspect.py                # 只读：库结构诊断（人类可读文本）
   ├─ enl_ops.py                    # stats/groups/missing/sync-sdb/enrich-dryrun/enrich-apply（人类可读文本）
   ├─ enl_import.py                 # 写：批量导入（人类可读文本）
   ├─ enl_attach.py                 # 写：给 refs.id 挂 PDF（人类可读文本）
   └─ docx_citations_to_endnote.py  # 写 Word：纯文本引用 → {Author, Year #RecID}
```

关键事实（来自 SKILL.md 与 `_config.py`，写插件时必须保留）：

- 库是 EndNote 2025 的 SQLite：**主库 `.enl`** 是写入目标，**`<主名>.Data/sdb/sdb.eni`** 是 EndNote 实际读写、检索脚本连接的副本；两者结构相同、内容必须同步，**写 `.enl` 后必须 sync `sdb.eni`**。
- PDF 落盘在 `<主名>.Data/PDF/<YYYYMMDDnn>/`，`file_res.file_path` 存的是相对该目录的路径。
- 所有连接都要注册自定义 collation：`ENCI_Base`、`ENCI_CaseSensitive`、`ENCIN_zh_CN`，否则 `no such collation sequence`。
- `refs` 上的 10 个触发器调用 EndNote 私有函数 `EN_MAKE_SORT_KEY`；写入流程是「备份 → 保存触发器 SQL → DROP → 写 refs/关联表 → 重建触发器 → sync sdb → 校验」，`enl_import.py` / `enl_attach.py` 已内置，**不要让 agent 手搓 SQL**。
- 只读检索用 `mode=ro` 打开 `sdb.eni`，EndNote 开着库也能并发查。
- 双库会漂移：用户在 EndNote 界面里的改动只写 sdb、不回写 `.enl`；此时 `sync-sdb` 会静默抹掉界面改动。**写前先 `stats` 比对，不一致先报用户。**

### 1.2 目标形态

一个 **Host-only 工具型 plugin bundle**：

- `index.js`：注册 8 个 `endnote_*` agent 工具；每个工具把调用转发给 `python/bridge.py`，读回一行 JSON。
- `cordis.patch.yml`：把 bundle 插入 profile 的 Host 配置，并带 `libPath` / `pythonPath` 两个部署参数。
- 打包同一份 `SKILL.md`（`skills/endnote/`），用 `ctx.skills.register()` 注册为 runtime skill，让 agent 既有「判断策略」又有「确定性工具」。
- 不写 Client、不打包 UI（v2 再谈，见 §10）。

---

## 2. 推荐目录结构

建议把插件源码目录放在 skill 仓库内（**源目录**；安装后 DSH 会链接/引用它，别删别改名）：

```
<repo-root>\
├─ SKILL.md                      # 保留（skill 的单一事实源，插件启动时读取并注册）
├─ config.json                   # 保留（未装插件、直接跑脚本时仍可用）
├─ references/                   # 保留（skill 的 references，注册时用 resourceBase 指向这里）
├─ cli/                      # 保留（现行脚本本体）
└─ plugin\                       # ← 新增：插件包根目录（DSH 安装目标）
   ├─ package.json               # manifest（§3）
   ├─ cordis.patch.yml           # bundle patch（§4）
   ├─ index.js                   # Host 入口：注册工具 + 注册 skill（§5）
   ├─ icon.svg                   # 插件图标（自包含 SVG，见 §3 备注）
   ├─ locale\
   │  ├─ en.json                 # { "meta": { "title", "description" } }（可选 "detail"）
   │  └─ zh.json                 # 同上（中文）
   ├─ docs\
   │  ├─ DETAIL.md               # 可选：只有「一张特性图 + 替代文本」时才配 meta.detail
   │  └─ DETAIL.zh.md            # 可选：中文版详情
   ├─ skills\
   │  └─ endnote\
   │     ├─ SKILL.md             # 发布副本（正文=去掉 frontmatter 的内容）
   │     └─ references\          # 发布副本（endnote-format.md 等）
   └─ python\                    # ← 发布副本：必须是自包含的，不能引用 ..\..\scripts
      ├─ bridge.py               # 新写：统一 JSON 信封 + 参数校验 + 调原脚本（§6）
      ├─ _config.py
      ├─ endnote_search.py
      ├─ enl_inspect.py
      ├─ enl_ops.py
      ├─ enl_import.py
      ├─ enl_attach.py
      └─ docx_citations_to_endnote.py
```

放置规则与理由：

1. **Python 包是拷贝，不是引用。** 发布包（tgz / 市场包）要能独立安装，`..\..\scripts` 这种相对跳出包外的路径在安装后不存在。用「改 `endnote/` → 由 `package.json` 的 `files` 一并打包」的流程；不做符号链接（Windows 上 junction 跨机发布不可靠）。
2. **技能文档随包分发**：实际实现为根目录 `SKILL.md` 由 `files` 打包（不再复制 `plugin/skills/endnote/` 副本），frontmatter 保留，便于同时作为 skill 使用。
3. **`icon.svg` 与 `locale/` 放包根**，`package.json` 的 `exports` 要显式导出 `./icon` 与 `./locale/*.json`（官方模板就是这样）。
4. **`docs/` 只放详情文档**，不放设计稿；详情图要求见 §3 备注。
5. 运行时不要读写包目录内的其它位置（安装后可能只读或位于 profile 下）：`bridge.py` 的临时产物写在系统 temp 或工具参数指定的路径。

---

## 3. `package.json`（按官方模板 + 本机版本）

```json
{
  "name": "dsh-endnote-tools",
  "version": "0.1.0",
  "private": true,
  "description": "EndNote 2025 文献库的检索与维护工具（Host 侧 Python 桥）",
  "type": "module",
  "main": "index.js",
  "exports": {
    ".": "./index.js",
    "./locale/*.json": "./locale/*.json",
    "./icon": "./icon.svg"
  },
  "files": [
    "index.js",
    "cordis.patch.yml",
    "locale/*.json",
    "docs",
    "icon.svg",
    "python",
    "skills"
  ],
  "engines": {
    "dsh": "^0.2.3-alpha.3"
  },
  "dsh": {
    "bundle": {
      "patch": "./cordis.patch.yml"
    }
  }
}
```

逐字段依据与注意：

- `name`：本地/自建插件用 `@local/<名字>` 是官方模板的约定；要发布到公共市场则换成你自己的 scope 并去掉 `private`。
- `type: "module"`：Host 入口按 ESM 解析（`index.js` 里用 `import` / `export`）。
- `main` / `exports["."]`：宿主加载入口；两者都写最稳（官方工具包同时有 `main` 和 `exports`）。
- `exports["./locale/*.json"]`、`exports["./icon"]`：locale 与图标要给宿主可解析的导出路径，否则详情页/插件列表取不到。
- `files`：发布打包白名单。**`python/` 和 `skills/` 必须在里面**，否则装完工具调不到脚本。
- `engines.dsh`：DSH 安装/启用时校验版本区间；本机 0.2.3-alpha.3，写 `^0.2.3-alpha.3`（预发布 caret 只允许同 0.2.x 线，升 0.3 必须手动改）。
- `dsh.bundle.patch`：声明 bundle patch 文件，安装时由宿主合并进 profile 的 Host 配置。
- **不要写 `dependencies`、不要写 install/build script**：Host-only bundle 不需要任何 npm 依赖；`node:child_process` / `node:fs` / `node:path` / `node:url` 全是内建。没有 `node_modules`、不跑 `pnpm`，安装路径最短。
- 配置项（`libPath` / `pythonPath`）**不靠** `export const Config`（那样要引入 `@deepseek-ai/schemastery`，从 profile 安装的 bundle 能否解析该依赖需确认），v1 直接从 `cordis.patch.yml` 的 `config` 读普通对象 + 环境变量兜底，见 §4/§5。

### 3.1 `locale/en.json` 与 `locale/zh.json`

```json
{
  "meta": {
    "title": "EndNote library tools",
    "description": "Search, import, attach PDFs, group and sync an EndNote 2025 library without opening EndNote."
  }
}
```

```json
{
  "meta": {
    "title": "EndNote 文献库工具",
    "description": "不打开 EndNote，直接检索、导入、挂 PDF、分组与同步 EndNote 2025 文献库。"
  }
}
```

规则（来自 dsh-doc 的 `references/plugin-details.md`）：

- `meta.title` / `meta.description` 是插件列表页必填；`meta.description` 用陈述句、sentence case，英文只首词大写。
- `meta.detail` **可选**，且只有当你确实提供「一张特性图 + 替代文本」的 `docs/DETAIL.md` 时才写，例如 `![检索结果与 PDF 路径](preview.svg)`；多语言用 `docs/DETAIL.zh.md`。**不要**为了凑详情页而写长文——有 `meta.detail` 却缺 `docs/DETAIL.md`、或文档超过 `pluginManager.detailMaxBytes`（默认 1 MiB）会直接报错，不会回退到 README。
- 详情图若用：自包含 SVG（无 `<text>`、无外部字体/图片、无脚本），建议 640×300，≤1 MiB。

---

## 4. `cordis.patch.yml`（注册 Host 工具型插件）

```yaml
- insert:
    - id: endnote
      name: 'dsh-endnote-tools'
      config:
        libPath: <library>.enl
        pythonPath: python.exe
        readTimeoutMs: 30000
        writeTimeoutMs: 180000
```

要点：

- `insert` 列表里每项 `{ id, name, config }`：`id` 是 profile 内的插件行 id（同名 entry 会冲突，取 `endnote` 即可），`name` 是 `package.json` 的包名，`config` 透传给 `apply(ctx, config)`。
- **`libPath` 必填**（EndNote 库路径随机器不同，不能写死在代码里；本机是 `<library>.enl`，YAML 里用正斜杠即可，避免反斜杠转义问题）。
- `pythonPath` 建议写死本机实测的 `python.exe`，因为这台机器 PATH 上没有 `py` 启动器、`python` 指向 miniconda；显式路径能避免 base 环境切换后解析错解释器。留空则回退 `ENDNOTE_PYTHON` 环境变量 → `python`。
- 超时可按需省略（代码里有默认值）。
- 该 patch 只做「插入插件行」，不替换其它 bundle 片段；`insert` 形式与官方 `templates/decoration/cordis.patch.yml` 完全一致。

---

## 5. Host 侧 `index.js`

### 5.1 骨架与生命周期

```js
// index.js — EndNote bundle 的 Host 侧
import { spawn } from 'node:child_process'
import { readFile } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

export const inject = ['tools']          // tools 是硬依赖；skills 是可选服务，运行时用 ctx.get() 取

const ROOT = path.dirname(fileURLToPath(import.meta.url))
const PY_DIR = path.join(ROOT, 'python')
const SKILL_DIR = path.join(ROOT, 'skills', 'endnote')

export async function apply(ctx, config = {}) {
  const libPath = config.libPath || process.env.ENDNOTE_LIB
  const pythonPath = config.pythonPath || process.env.ENDNOTE_PYTHON || 'python'
  const readTimeoutMs = config.readTimeoutMs ?? 30000
  const writeTimeoutMs = config.writeTimeoutMs ?? 180000

  if (!libPath) throw new Error('endnote: 缺少 libPath（在 cordis.patch.yml 的 config.libPath 配置 EndNote 主库 .enl 路径）')

  const call = (op, params, timeoutMs, signal) =>
    runPython({ pythonPath, libPath, op, params, timeoutMs, signal })

  registerTools(ctx, call, readTimeoutMs, writeTimeoutMs)
  await registerSkill(ctx)
}
```

依据（都是 dsh-doc 里文档化的形态，勿改）：

- Host 插件导出 `apply(ctx, config)`，可另导出 `inject` 声明依赖服务；不要与 `default export class` 两种形式混用。
- `ctx.tools.register(definition)` 返回 disposer，注册本身挂在插件 ctx 的生命周期上；必须在 `apply` 内注册（不要模块顶层 register）。
- `ctx.tools` 是硬依赖；`ctx.skills` 是 optional 服务，用 `ctx.get('skills')` 取并判空，别放进 `inject`，否则没启用 skills 的 profile 会加载失败。

### 5.2 `child_process` 调 Python（完整示意，Windows 可用）

```js
/**
 * 调用 python/bridge.py <op>，从 stdin 传参数 JSON，读 stdout 最后一行 JSON 信封。
 * 不经过 shell，路径含空格/中文也安全；stderr 只进错误信息，不污染 JSON。
 */
function runPython({ pythonPath, libPath, op, params, timeoutMs, signal }) {
  return new Promise((resolve, reject) => {
    const child = spawn(pythonPath, [path.join(PY_DIR, 'bridge.py'), op], {
      cwd: PY_DIR,                       // 让 bridge.py 能 import 同目录脚本
      windowsHide: true,                 // 不弹黑框
      stdio: ['pipe', 'pipe', 'pipe'],
      env: {
        ...process.env,
        ENDNOTE_LIB: libPath,            // 库路径走环境变量，避免命令行转义问题
        PYTHONUTF8: '1',                 // Windows 下强制 UTF-8 stdin/stdout
        PYTHONIOENCODING: 'utf-8',
      },
    })

    let stdout = ''
    let stderr = ''
    let settled = false
    let timer = null

    const finish = (fn, value) => {
      if (settled) return
      settled = true
      if (timer) clearTimeout(timer)
      fn(value)
    }
    const abort = () => { try { child.kill() } catch {} ; finish(reject, new Error(`endnote ${op} 已取消`)) }

    timer = setTimeout(() => {
      try { child.kill() } catch {}
      finish(reject, new Error(`endnote ${op} 超时（${timeoutMs} ms）`))
    }, timeoutMs)

    signal?.addEventListener('abort', abort, { once: true })
    child.on('error', err => {
      finish(reject, new Error(
        `无法启动 Python（${pythonPath}）：${err.message}。请在 cordis.patch.yml 里配置 config.pythonPath 指向可用的 python.exe`,
      ))
    })
    child.stdout.setEncoding('utf8').on('data', chunk => { stdout += chunk })
    child.stderr.setEncoding('utf8').on('data', chunk => { stderr += chunk })

    child.on('close', code => {
      signal?.removeEventListener('abort', abort)
      const line = stdout.trim().split('\n').pop() || ''      // stdout 只认最后一行信封
      let envelope
      try {
        envelope = JSON.parse(line)
      } catch {
        return finish(reject, new Error(
          `endnote ${op}: Python 输出不是 JSON（exit=${code}）\nstdout: ${tail(stdout)}\nstderr: ${tail(stderr)}`,
        ))
      }
      if (envelope.ok === false) {
        const e = envelope.error || {}
        return finish(reject, new Error(`endnote ${op} 失败：${e.type || 'Error'}: ${e.message || '未知错误'}\nstderr: ${tail(stderr)}`))
      }
      if (code !== 0) return finish(reject, new Error(`endnote ${op} 退出码 ${code}\nstderr: ${tail(stderr)}`))
      finish(resolve, envelope.data)
    })

    // 参数从 stdin 进，避免 Windows 命令行引号/中文的转义坑
    child.stdin.end(JSON.stringify(params ?? {}))
  })
}

const tail = (s, n = 2000) => (s.length > n ? '…' + s.slice(-n) : s)
```

工程要点（每条都是踩过的坑）：

1. **`spawn` 而不是 `exec`**：`exec` 走 shell，Windows 上路径空格、中文、`&` 都会炸，还有命令注入面；参数用数组传，**永远 `shell: false`（默认）**。
2. **参数走 stdin 的 JSON**，不要拼进 argv：`{"query":"蛋白冠"}` 这类值经 `JSON.stringify` 后不会被引号规则破坏。
3. **stdout 只允许一行 JSON**：`bridge.py` 里所有诊断输出走 stderr；index.js 取 `stdout` 最后一行做 `JSON.parse` 很稳（多打的日志也不会毁掉信封）。
4. **编码**：`PYTHONUTF8=1` + `PYTHONIOENCODING=utf-8`，JS 侧 `setEncoding('utf8')`；否则 Windows 默认 GBK 会在中文标题/作者上乱码。
5. **超时与取消**：`setTimeout` 到点 `child.kill()`；同时监听 `exec.signal`（`ToolDefinition.execute` 的第二个参数 `ToolRunContext` 明确带 `signal: AbortSignal`，契约要求工具必须观察或转发它）。`settled` 标志防止 close 后二次 settle。
6. **错误包装**：把 Python 的 `stderr` 尾部（截断到 2 KB）带进 `Error.message`——工具失败时模型能直接读到「no such collation sequence」「lib 指向的文件不存在」这类可操作信息；不要吞掉。
7. **路径基准**：一律 `fileURLToPath(import.meta.url)` 推包内路径，**不依赖 `process.cwd()`**（DSH 进程的 cwd 是会话工作区，不是插件目录）。

### 5.3 一个工具的完整注册示例（`endnote_search`）

```js
function registerTools(ctx, call, readTimeoutMs, writeTimeoutMs) {
  ctx.tools.register({
    name: 'endnote_search',
    description:
      '在 EndNote 2025 文献库里按关键词/标题/作者/年份/关键词字段/摘要做大小写不敏感的子串检索，返回命中条目的 id、标题、作者、年份、期刊与 PDF 数量。只读，不写库。找库里的文献、确认某篇是否在库时用。',
    parameters: {
      query:  { type: 'string', required: true, description: '检索词（关键词、标题或作者片段，大小写不敏感）。' },
      field:  { type: 'string', enum: ['all', 'title', 'author', 'year', 'keywords', 'abstract'], description: '检索字段，默认 all。' },
      limit:  { type: 'integer', description: '最多返回条数，默认 20，最大 100（超出按 100 处理）。' },
    },
    // 只读工具可声明并发安全；写工具必须省略此方法（省略=exclusive）
    isConcurrencySafe: () => true,
    timeoutMs: readTimeoutMs,
    output: {
      schema: {
        type: 'object',
        additionalProperties: false,
        properties: {
          query: { type: 'string', required: true },
          count: { type: 'integer', required: true },
          results: {
            type: 'array',
            required: true,
            items: {
              type: 'object',
              additionalProperties: false,
              properties: {
                id: { type: 'integer', required: true },
                title: { type: 'string', required: true },
                authors: { type: 'string' },
                year: { type: 'string' },
                journal: { type: 'string' },
                pdf_count: { type: 'integer', required: true },
              },
            },
          },
        },
      },
      render: (_args, value) => {
        const lines = value.results.map(
          r => `- id=${r.id} | ${r.year || '?'} | ${r.title} | ${r.authors || ''} | ${r.journal || ''} | pdf=${r.pdf_count}`,
        )
        return [{ type: 'text', text: `命中 ${value.count} 条（query=${value.query}）\n` + lines.join('\n') }]
      },
    },
    async execute(args, exec) {
      const limit = Math.min(Math.max(Number(args.limit) || 20, 1), 100)
      return call('search', { query: args.query, field: args.field || 'all', limit }, readTimeoutMs, exec.signal)
    },
  })

  // ... 其余 7 个工具同构：name/description/parameters/output/execute
}
```

API 事实（以本机 DSH 源码与文档为准，**不要改名**）：

| 项 | 事实 |
|---|---|
| 注册入口 | `ctx.tools.register(tool: ToolDefinition): () => void`（`ToolsService`，`@deepseek-ai/dsh-tools`） |
| `ToolDefinition` | `extends ToolSchema`：`name`、`description`、`parameters`、`deferLoading?`、`output`（必填）、`execute(args, exec)`、`timeoutMs?`、`isConcurrencySafe?(args)`、`presentCall?(args)`、`presentResult?(args, result)`、`guidance?` |
| 参数规格 | `parameters` 是「参数名 → spec」的映射，spec 里用 `type` / `description` / `enum` / `items` / `properties` / `additionalProperties` / **`required: true`（写在参数对象内部）**，不是 JSON Schema 的 `required: [...]` 数组 |
| 输出声明 | `output.schema` 用 `JsonSchemaNode`（同样 `required: true` 写在属性内）；`output.render(args, value)` 返回 `ContentBlock[]`，文本块形如 `{ type: 'text', text: '...' }` |
| 模型看到什么 | **只有 `render` 返回的 content**（`value` 只用于校验与展示投影）。所以 render 必须把模型需要的字段都写进文本——别指望 `value` 自动可见 |
| 执行上下文 | `execute(args, exec)` 的 `exec` 是 `ToolRunContext`：`exec.signal`（AbortSignal，必读）、`exec.agent?`、`exec.callId`、`exec.deferContext()`、`exec.concludeTurn()` |
| 错误 | `execute` 里直接 `throw new Error(...)` 即可，管道会把 message 作为失败内容返回给模型；不要自己 try/catch 成成功返回 |
| 并发 | `isConcurrencySafe` **只有返回 `true` 才并行**；省略、抛错、返回非 `true` 都是 exclusive——写库工具（import/attach/sync/enrich）一定省略 |
| 提示词 | 新工具不要把说明塞进 `guidance`（官方明确不鼓励），把行为写进 `description` 与参数描述 |

**为什么不 `import { defineTool } from '@deepseek-ai/dsh-tools'`**：官方包内部用 `defineTool` 做校验，但第三方 bundle 从 profile 安装后能否解析到 DSH 安装目录里的 `@deepseek-ai/dsh-tools` 需要确认（现有官方插件是 workspace 内互相链接的）。`ctx.tools.register` 接受结构符合 `ToolDefinition` 的普通对象（注册时会 `assertToolDefinition` 校验），所以 **v1 零 import**，不要引入解析风险。若将来要 import，先按 `references/packages.md` 核对依赖安装策略。

---

## 6. Python 桥：`python/bridge.py` 与需要先做的改造

### 6.1 现状缺口

| 脚本 | 当前 stdout | 对工具化的影响 |
|---|---|---|
| `endnote_search.py` | `json.dumps(...)` | 只有它已可被机器解析（`list`/`search`/`detail` 三个子命令） |
| `enl_inspect.py` | 人类可读文本 | 需加 `--json` 或桥层解析（不推荐解析） |
| `enl_ops.py` | 文本 + CSV 报告 | 需加 `--json` |
| `enl_import.py` | 文本（"计划导入 N 条"、"IMPORT DONE"） | 需加 `--json` |
| `enl_attach.py` | 文本 | 需加 `--json` |
| `docx_citations_to_endnote.py` | 文本 | 需加 `--json` |

### 6.2 推荐改造（工作量小、可单测）

1. 给 5 个「文本输出」脚本加 `--json`：开启时 **stdout 只打印一行 JSON**，原有中文提示改 `print(..., file=sys.stderr)`。
2. 新增 `python/bridge.py`：读 stdin JSON → 按 `op` 调对应脚本（`subprocess` 或 import）→ 统一信封输出。**v1 建议 `subprocess` 调脚本本身**（改动最小、CLI 可复现、错误隔离），参数表在 bridge 里集中翻译：

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EndNote 工具桥：stdin 读 JSON 参数，stdout 输出单行 JSON 信封。

用法：python bridge.py <op>
op ∈ doctor | list | search | detail | groups | stats | import | attach | citations | sync
env：ENDNOTE_LIB（主库 .enl 绝对路径，必须）
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get("ENDNOTE_LIB", "").strip()


def run(script, argv):
    cp = subprocess.run(
        [sys.executable, os.path.join(HERE, script), *argv, "--json"],
        capture_output=True, text=True, encoding="utf-8", cwd=HERE,
    )
    if cp.returncode != 0:
        sys.stderr.write(cp.stderr[-2000:])
        raise RuntimeError((cp.stderr.strip().splitlines() or [f"{script} exit {cp.returncode}"])[-1])
    line = cp.stdout.strip().splitlines()[-1]
    return json.loads(line)


def main():
    op = sys.argv[1] if len(sys.argv) > 1 else ""
    params = json.loads(sys.stdin.read() or "{}")
    if not LIB:
        raise RuntimeError("缺少 ENDNOTE_LIB 环境变量（由插件 cordis.patch.yml 的 config.libPath 注入）")
    if op == "search":
        data = run("endnote_search.py", ["search", params["query"],
                                         "--field", params.get("field", "all"),
                                         "--limit", str(params.get("limit", 20)),
                                         "--lib", LIB])
    elif op == "detail":
        data = run("endnote_search.py", ["detail", str(params["id"]), "--lib", LIB])
    elif op == "doctor":
        data = run("enl_inspect.py", ["--lib", LIB])      # 加 --json 后返回结构摘要
    elif op == "import":
        # 写操作：先把 papers 写到临时文件，再 dry-run/正式执行
        ...
    else:
        raise RuntimeError(f"未知 op: {op}")
    return data


if __name__ == "__main__":
    try:
        data = main()
        print(json.dumps({"ok": True, "data": data}, ensure_ascii=False))
    except Exception as e:  # 统一结构化错误，index.js 侧读 error.type/message
        print(json.dumps({"ok": False, "error": {"type": type(e).__name__, "message": str(e)}}, ensure_ascii=False))
        sys.exit(3)
```

3. 统一返回约定（index.js 与 bridge 的契约）：

```json
成功：{"ok": true,  "data": { ... }}
失败：{"ok": false, "error": {"type": "RuntimeError", "message": "可读的中文原因"}}
```

- 退出码：成功 0；已知业务失败 3（仍然有 JSON 信封）；解释器/导入级崩溃才可能是非 0 且无信封——index.js 已处理该分支。
- 所有 Python 诊断信息走 stderr，**stdout 永远只有一行 JSON**。

### 6.3 需要补的小接口（按工具定义）

- `enl_inspect.py --json`：输出 `{tables:[...], counts:{refs,groups,file_res}, sdb:{exists,size}, triggers:[...]}`，供 `doctor` 用。
- `enl_ops.py`：`stats --json` 已有计数逻辑，输出 `{enl:{refs,...}, sdb:{refs,...}, consistent:bool, groups:[{id,name,count}]}`。
- `enl_import.py --json`：输出 `{dry_run, planned, new_ids, refs_count, file_res_new, group, backups:[...]}`。
- `enl_attach.py --json`：输出 `{ref_id, pdf, dest, replaced, file_res_id}`。
- `enl_ops.py sync-sdb --json`：输出 `{backup, enl_counts, sdb_counts, consistent}`。
- `docx_citations_to_endnote.py --json`：输出 `{docx, map, converted, unmatched:[{cite, reason}], residual_brackets, backup}`。

---

## 7. 建议暴露的工具清单

统一约定：

- 名字前缀 `endnote_`，全小写下划线（不与 `run_code` 等保留名冲突）。
- 所有工具的 `description` 用中文写清「做什么 / 只读还是写库 / 何时用」；写工具明确 **先 dry-run**。
- 写工具一律 `isConcurrencySafe` 省略（exclusive）+ `timeoutMs` 用 `writeTimeoutMs`。
- 返回结构里必须带 `id`（后续 `detail`/`attach` 的锚点）与 `ok/error` 语义。

| 工具 | 读/写 | 参数 | 返回 data（JSON） | 为什么适合给 agent |
|---|---|---|---|---|
| `endnote_doctor` | 只读 | 无 | `{python:{path,version}, lib:{path,exists,size}, sdb:{path,exists}, counts:{refs,groups,file_res}, consistent:bool, backups:[…]}` | 插件装完第一件事就是自检；把「解释器/库路径/双库是否一致」变成一次调用，避免模型反复试跑脚本猜错误 |
| `endnote_list` | 只读 | 无 | `{total, year_range:[min,max], sdb_path, pdf_root}` | 一次调用给出库规模与年份跨度，方便 agent 决定检索策略与是否需要分页 |
| `endnote_search` | 只读 | `query`(必填)、`field`(all/title/author/year/keywords/abstract)、`limit`(≤100) | `{query, field, count, results:[{id,title,authors,year,journal,pdf_count}]}` | 最高频动作；结构化 id 让 agent 能接着调 `detail`/`attach`，而不是靠标题猜 |
| `endnote_detail` | 只读 | `id`(必填) | `{id, …非空字段…, pdf_paths:[…], url_decoded}` | agent 需要摘要/DOI/PDF 绝对路径时用；字段裁剪后单条通常 < 2 KB，适合进上下文 |
| `endnote_groups` | 只读 | 无 | `{groups:[{id,name,count}], total_members, empty_groups:[…]}` | 导入/归组前必须知道 group_id；也用于发现「分组在 sdb 有、enl 没有」的漂移信号 |
| `endnote_import` | 写 | `papers`(数组，必填)、`groupId?`、`groupName?`、`dryRun?`(默认 true) | `{dry_run, planned, new_ids, refs_count, group, backups}` | 批量导入是本 skill 的核心写操作；默认 dry-run + 返回计划，模型先把摘要给用户确认再真正写，符合 skill 的安全约定 |
| `endnote_attach` | 写 | `id`(必填)、`pdfPath`(必填)、`dryRun?`(默认 true) | `{ref_id, pdf, dest, replaced, file_res_id}` | 单条补 PDF 是高频小操作；返回最终落盘路径，用户可核对 |
| `endnote_citations` | 写 docx | `docxPath`(必填)、`mapPath?`、`dryRun?`(默认 true) | `{docx, converted, unmatched:[{cite,reason}], residual_brackets, backup}` | 把 `[n]`→`{Author, Year #RecID}` 的复杂流程封装成一次调用；`unmatched` 明确告诉 agent 哪些引用没法映射，让它去问用户而不是硬编 |
| `endnote_sync` | 写（危险） | `direction`(`enl→sdb` 唯一支持)、`confirm`(必须为 true) | `{backup, enl_counts, sdb_counts, consistent}` | 双库漂移的修复入口；**强制 `confirm:true` + 先 `doctor` 对比**，因为 sync 会抹掉 EndNote 界面里未回写的改动 |

补充建议（可选，不进 v1）：`endnote_stats`（计数/字段缺失，只读）可与 `doctor` 合并；`endnote_enrich`（联网补元数据）建议 v2 再开，理由见 §12。

**为什么这些工具适合给 agent（横向理由）**：

1. **边界小而确定**：每个工具对应一个用户会说的动作（「找一下 X」「把这篇挂 PDF」「导进库里」），参数少、返回 JSON 稳定，模型不需要记 SQL 与文件布局。
2. **写操作可预演**：`dryRun` 默认 true，把「变更摘要 → 用户确认 → 执行」固化成工具契约，而不是靠提示词自律。
3. **返回可继续操作**：一律返回 `id` / 绝对路径 / 计数，模型能链式调用 `search → detail → attach`。
4. **有界输出**：limit 上限、字段裁剪、错误只回 stderr 尾部 2 KB，避免一次检索把库全倒进上下文。
5. **不把脆弱细节交给模型**：触发器、关联表、collation、双库同步都在 Python 里；模型只看到「库一致性是否 OK」。

---

## 8. SKILL 文本如何随插件发布

### 8.1 打包与注册

- 发布副本放 `plugin/skills/endnote/SKILL.md` + `plugin/skills/endnote/references/`（`endnote-format.md` 等）。
- 插件启动时读取正文并注册为 **runtime skill**（`ctx.skills` 是可选服务）：

```js
async function registerSkill(ctx) {
  const skills = ctx.get('skills')
  if (!skills) return                       // 该 profile 未启用 skills：工具仍可用，只是没有策略文本
  const raw = await readFile(path.join(SKILL_DIR, 'SKILL.md'), 'utf8')
  const content = stripFrontmatter(raw)     // frontmatter 字段改由结构字段提供
  ctx.effect(() => skills.register({
    name: 'endnote',
    description:
      'EndNote 2025 文献库的本地检索与维护：按标题/作者/年份/关键词/摘要找论文，导入文献（含 PDF 与分组）、给条目挂 PDF、分组维护、主库与 sdb 副本同步、Word 纯文本引用转 EndNote 临时引用。',
    whenToUse: '用户说「在 EndNote 里找某篇论文」「查库里有没有 X」「往库里导入论文」「给某条挂 PDF」「Word 引用转 EndNote」时使用。',
    content,
    source: 'custom',
    provider: 'dsh-endnote-tools',
    resourceBase: { kind: 'directory', path: SKILL_DIR },   // 让 references/ 可按 skill 目录解析
    invocation: { modelInvocable: true, userInvocable: true },
  }))
}
```

API 事实：`ctx.skills.register(skill: SkillRegistration)`，`SkillRegistration = Omit<SkillDefinition,'invocation'|'provider'> & { invocation?, provider? }`；`SkillDefinition extends SkillSummary { content, metadata? }`，而 `SkillSummary` 必带 `name/description/invocation/source/provider`，可选 `path/whenToUse/resourceBase`。`resourceBase` 三种形态：`{kind:'directory', path}` / `{kind:'url', url}` / `{kind:'opaque', description}`。

### 8.2 关键：不要和用户已有的同名 skill 打架

Skill 目录分层优先级：**project 条目 > runtime 条目 > user 条目**（同层同名，runtime 条目首个注册胜出并告警）。因此：

- 插件注册的是 **runtime** skill。若用户仍把这份 skill 放成 project 级（工作区 `.dsh/skills` 之类），**project 条目会遮蔽插件注册**，用户看到的还是旧正文。
- 启用插件后，建议**移除/改掉**现有独立安装的那份 `endnote` skill；或者反过来——只在插件里发一份，不再单独安装。
- 具体用户级/project 级 skill 目录路径以 `dsh-doc` 的 `references/skills.md` 为准（本次未读）。

### 8.3 技能 + 工具同时存在时，agent 怎么用（写进 SKILL.md 的新章节）

建议在 SKILL.md 加一节（**发布副本**必须有，否则 agent 会继续绕过工具直接跑 `python cli/...`）：

```markdown
## 在 DSH 插件环境下

本 skill 已随 `dsh-endnote-tools` 插件发布，同时提供 `endnote_*` 工具。使用顺序：

1. 先调工具，不跑脚本：检索 `endnote_search` → `endnote_detail`；导入 `endnote_import`（先 dry-run）；
   挂 PDF `endnote_attach`（先 dry-run）；分组 `endnote_groups`；引用转换 `endnote_citations`（先 dry-run）；
   修复双库漂移 `endnote_doctor` → 报告差异 → 用户确认后 `endnote_sync(confirm=true)`。
2. 工具不可用（插件未启用/报错）时，才按本文档的 `python cli/...` 命令行方式手工执行，并把报错原文贴给用户。
3. 工具返回 `dry_run: true` 的计划时，先把变更摘要给用户看，确认后再以 `dryRun: false` 重调。
4. 工具与脚本文档冲突时，**以工具返回为准**（工具是同一份 Python 的固定入口）。
```

原则：**skill 负责「判断与策略」**（检索词怎么放宽、命中多条怎么选、写库前要用户确认、双库漂移怎么处理），**工具负责「确定性操作」**。两者不要重复描述参数细节——参数细节在工具的 `description`/参数描述里，SKILL.md 只写工作流与安全边界。

---

## 9. 版本策略与安装/验证

### 9.1 版本策略

| 对象 | 版本 | 说明 |
|---|---|---|
| 插件包 | `0.1.0` | 语义化版本；`0.1.x` 修 bug、`0.2.0` 加工具/改返回结构、`1.0.0` 稳定 |
| `engines.dsh` | `"^0.2.3-alpha.3"` | 下界=已实测 DSH 版本；DSH 升 0.3 或改工具注册 API 时必须同步提升并重测 |
| SKILL.md frontmatter `version` | 保留 `1.1.0` | skill 内容版本；与插件版本独立，发布说明里写清「插件 0.1.0 内置 skill 1.1.0」 |
| 工具返回结构 | 从 v1 起冻结 `id/count/ok/error` 语义 | 变更返回字段 = 小版本升级，并在 `docs/CHANGELOG.md` 写明 |

升级 DSH 后的检查动作：读安装包 `package.json` 的 `version` → 若与 `engines.dsh` 下界不一致，先冒烟（§9.3）→ 全过再改 `engines.dsh` 与 `package.json.version` → 重新安装/启用。

### 9.2 安装与启用流程（按文档，标注不确定处）

推荐路径（**plugin_manager**，官方插件/Bundle 流程）：

1. 确认插件目录就绪：`<repo-root>`（含 `package.json` / `cordis.patch.yml` / `index.js` / `python\`）。
2. `plugin_manager` → `action: "install_bundle"`，`target` 传该目录的绝对路径（工具描述里 `target` 接受插件 entry id、bundle 包名或安装 spec；本地目录按安装 spec 处理——**这一点建议实测确认**）。
3. 安装会执行包内 install script（本包没有），无需 `approvedBuilds`。
4. 看返回的 `application` 字段（权威）：`applied` = 已生效，无需重启；`restart-required` = 让用户重启 Harness 后再生效。
5. 用 `plugin_manager action:"list_plugins"` 确认条目存在、`enabled: true`、`version` 正确；必要时 `action:"set_plugin"` 显式启用。
6. 不要手写 profile 的 `package.json` / `cordis.patch.yml`，也不要在 profile 里跑 `pnpm`（官方明确禁止）。

**`install_local_workbench` 与本流程的关系**：该工具是「把构建好的本地 workbench `.tgz` 装进当前 Desktop Profile」的通道（安装目标为 tgz，最大 8 MiB，影响本 Profile 全部会话；`replace` 仅在用户授权更新时用）。它**不是**普通工具型 bundle 的默认安装入口；本插件应先走 `plugin_manager install_bundle`。若将来要发成 tgz workbench，再走该工具并注明需用户批准构建脚本。

不确定项（安装前先实测/查资料确认）：

- `install_bundle` 对「本地目录绝对路径」的 spec 语法与是否需要先 `pnpm pack`。
- 本地目录安装后是「链接到源目录」还是「复制」——若为链接，`plugin` 目录不能移动/删除；若为复制，改代码后要重新安装才能生效。
- Host 侧代码改动是否支持热重载：文档提到「HMR 下对行 set_plugin(enabled:true) 可 recompose」，但 GUI 的 client 插件 HMR 另有前提（`pnpm run dev:web` 在跑）。**最保险：改 Host 代码后重启 Harness 再验证**，不要向用户承诺自动热更新。

### 9.3 安装后验证清单（缺一不可）

| # | 检查点 | 方法 | 期望 |
|---|---|---|---|
| 1 | 插件行存在且启用 | `plugin_manager list_plugins` | `dsh-endnote-tools` 0.1.0，enabled，application=applied |
| 2 | 工具已注册 | cordis_inspect（host）`Service.listTools`（tools 服务） | 列表含 8 个 `endnote_*` |
| 3 | 解释器与库可用 | 新会话里让 agent 调 `endnote_doctor` | `python.path` 为 `python.exe` 实际路径、`lib.exists=true`、`counts.refs>0` |
| 4 | 只读链路 | `endnote_search("protein")` | `count>0`，条目带 id/title/pdf_count |
| 5 | 单条链路 | `endnote_detail(id)` | 含 `pdf_paths`，与库里实际文件一致 |
| 6 | 写链路（干跑） | `endnote_import({papers:[…], dryRun:true})` | `dry_run:true`、`planned` 正确、无文件写入 |
| 7 | skill 已注册 | cordis_inspect `Service.listSkills` 或让 agent 观察 skill 目录 | `endnote` 存在，来源为 runtime |
| 8 | 失败可读 | 把 `config.libPath` 改成不存在的路径后调 `doctor` | 明确报「lib 指向的文件不存在」，而不是 node 堆栈 |
| 9 | 卸载干净 | `plugin_manager` 禁用/移除后 | 工具消失，无残留 profile 配置 |

验证用话术（给验证者）：在**新会话**里说「用 endnote_doctor 检查库状态」「在 EndNote 库里搜 protein corona」「先 dry-run 导入一篇测试文献」，观察工具调用与返回即可，不需要读源码。

---

## 10. 未来可选：UI 面板 / 配置页（v2，不进 v1）

v1 只做 Host 工具，用户看不到面板——这是刻意的：UI 会引入 Client 模块、构建产物和额外的生命周期，收益低。

将来要做的话（依据 `references/host-plugin.md` + `templates/decoration`）：

1. `package.json` 加 `exports["./client"]`、`files` 加 `client.js`、`dsh.client` 声明平台/注入点。
2. `client.js` 用 `window.__ModuleLoader__.load({ id, factory(require) { … } })` 返回 `{ inject: ['slots'], apply(ctx) { … } }`，通过 `ctx.slots.inject('conversation.composer.dock', () => ctx.slots.register({ name, id, order }, Component))` 挂 UI（这是官方 decoration 模板的形态）。
3. 「配置页」需要**持久化配置**，要用 `export const Config`（schemastery schema）把字段写进 profile 配置，并读 `references/configuration.md` 的持久化规则——本次未读该文档，**实施前必须补读**；同时要确认从 profile 安装的 bundle 能否解析 `@deepseek-ai/schemastery`（否则要么内置，要么放弃 schema 校验）。
4. 面板里能做的轻量价值：库概览卡片、上次导入报告、双库一致性红绿灯。**写操作仍留在工具侧**，面板只读 + 跳转。
5. 注意 Client 改动要重建 Web 产物并刷新页面才可见；Host 改动与 Client 改动的生效路径不同，别混为一谈。

---

## 11. 风险与限制

| 风险 | 具体表现 | 缓解 |
|---|---|---|
| Python 解释器发现 | PATH 无 `py`；`python` 指向 miniconda，用户切换 base/Conda 后可能解析到别的版本；解释器被卸载则 `spawn ENOENT` | `config.pythonPath` 显式写 `python.exe`；`doctor` 返回 `sys.executable` + `sys.version`；spawn 失败给中文指引（已在 §5.2 包装） |
| Python 依赖 | 目前**零第三方依赖**（全部标准库），但未来若引入需要装包 | 发布前在干净 venv 里跑 `python -c "import …"` 冒烟；若引入依赖，改为「插件安装脚本 + 版本锁定」或内置 wheel，并在 DETAIL 写明 |
| EndNote 版本/schema 变更 | EndNote 升级可能改表结构、触发器或私有函数，脚本报 `no such table/function` | `doctor` 校验关键表与触发器存在；失败时**不要自动修**，报「EndNote 版本可能不兼容」；保留 `docs/endnote-format.md` 作为对照 |
| Windows 路径 | 中文/空格路径、反斜杠、YAML 转义 | 代码侧 `path.join` + `fileURLToPath`；YAML 用正斜杠；参数不拼 shell；实测目录名 `D:\data\EndNote`、用户名可能含中文 |
| 编码 | 中文标题/作者在 GBK locale 下乱码或 `UnicodeDecodeError` | `PYTHONUTF8=1`、`PYTHONIOENCODING=utf-8`、JS `setEncoding('utf8')`、`json.dumps(..., ensure_ascii=False)` |
| EndNote 正在运行 | 只读检索可并存（`mode=ro` 打开 `sdb.eni`）；写入改 `.enl` 后 EndNote 可能仍读旧缓存，且用户界面改动只写 sdb 不回写 enl | 工具不启动/不关闭 EndNote；写后提示用户「关闭并重开库」；`doctor` 比双库计数，漂移先报告 |
| 双库漂移 | `enl→sdb` 同步会抹掉用户在界面里的改动（如删分组） | `endnote_sync` 强制 `confirm:true` + 前置 `doctor` 对比；不一致时先返回差异让用户选方向，不自动同步 |
| 并发写 | 同一库两次 import/sync 并发会互相覆盖备份、触发器 DROP/重建交叉 | 写工具省略 `isConcurrencySafe`（exclusive）；只读工具显式 `true`；bridge 内可用锁文件（`%TEMP%\endnote-tool.lock`）再兜一层 |
| 超时/长任务 | `enrich` 联网可能几十秒到几分钟；import 大批量超过工具预算 | 只读 30 s / 写 180 s 两档；`timeoutMs` 与内部 kill 一致；长任务返回「已取消，可缩小批量」；v2 可考虑后台 job |
| 输出体积 | 检索把整个库倒进上下文；detail 字段过多 | `limit` 上限 100、摘要行裁剪、detail 只返回非空字段（现脚本已如此），render 里再截断标题到 120 字符 |
| 安全（写权限） | 工具能被模型直接调用去改库、复制任意 PDF、改 Word 文档 | 写工具默认 `dryRun:true`；路径白名单（`.pdf`/`.docx` 扩展存在校验）；备份强制；危险操作（sync）要 `confirm:true`；必要时接 `tools/pre-execute` 审批策略（v2） |
| 隐私 | `enrich` 会把标题/DOI 发到 OpenAlex / Crossref | v1 不暴露 enrich；将来暴露时默认 `dryRun` 且 description 明示「会联网」 |
| 安装面 | 本地目录安装可能是链接（源目录不能删/移动）；文件清单漏打 `python/` 会让工具装完即坏 | §9.2 确认链接/复制语义；`files` 必含 `python`、`skills`；装完按 §9.3 验证 |
| 文档面 | `meta.detail` 与 `docs/DETAIL.md` 不匹配会直接报错 | 要么不写 `meta.detail`，要么严格「一张图 + 替代文本」；注意 1 MiB 上限 |
| 第三方 API 解析 | import `@deepseek-ai/dsh-tools` / `schemastery` 可能解析失败 | v1 零 import（普通对象 + patch config）；将来要 import 时先读 `references/packages.md` 并实测 |

---

## 12. 待确认问题（实施前解决，不要猜）

1. `plugin_manager install_bundle` 对本地目录 spec 的确切写法，以及安装是链接还是复制。
2. Host 侧代码改动的生效方式：重启 vs `set_plugin(enabled:true)` recompose（以返回的 `application` 为准，最保险是重启）。
3. 持久化配置：`references/configuration.md` 未读；`export const Config`（schemastery）在 profile 安装的 bundle 里能否解析依赖。
4. 用户级/project 级 skill 目录的确切路径与优先级边界：`references/skills.md` 未读。
5. `ParameterSchemaSpec` 是否支持 `minimum`/`maximum`/`pattern`/`default`（本文示例只用 `type/description/enum/items/properties/additionalProperties/required`，其余在 execute 里代码校验，避免踩未支持字段）。
6. `enrich`（OpenAlex/Crossref 联网补全）是否进 v1：牵涉联网、写库、长时，建议 v2 单独评估。
7. 是否需要给 agent 暴露「合并两个库」能力（SKILL.md 第十一节只有概要流程，不是脚本）。

## 13. 依据与参考

- dsh-doc skill：`D:\apps\DSH Desktop\resources\app.asar\node_modules\@deepseek-ai\dsh-agent-preset\skills\dsh-doc\`
  - `references/plugin-development.md`、`references/host-plugin.md`、`references/tool-design.md`、`references/mcp-bundle.md`、`references/packages.md`、`references/dsh-version.md`、`references/plugin-details.md`、`references/compositions.md`
  - `templates/decoration\package.json`、`cordis.patch.yml`、`index.js`、`client.js`
- 本机源码参照：`@deepseek-ai/dsh-tools/src/contracts.ts`（`ToolDefinition`/`ToolRunContext`）、`@deepseek-ai/dsh-tool-todo/src/index.ts`（`ctx.tools.register` 真实用法）
- 本机服务：cordis_inspect `Runtime.getVersion`、`Service.listService`（tools / skills）
- skill 本体：`<repo-root>\SKILL.md`、`scripts\_config.py` 及各脚本

---

文档依据的 DSH 版本：0.2.3-alpha.3
---

## 附：v2.0 落地进度（2026-12-09）

本文档写作时脚本层只有 `endnote_search.py` 输出 JSON；随后按本文档方案完成重构，现状：

- `endnote/` 纯 Python 包已完成：config / db / groups / refs / tx / sync / importer / attach / enrich / citations / doctor，零三方依赖
- 9 个 CLI 全部支持 `--json`：`endnote_doctor`、`endnote_search`、`enl_ops`(6 子命令)、`enl_import`、`enl_attach`、`docx_citations_to_endnote`、`enl_inspect`
- 离线 unittest 23 项通过（合成 .enl + sdb，含 10 触发器；覆盖双写回滚、分组 BLOB、导入查重、附件追加、Word 引用跨 run）
- 真实库临时副本上完成写入回归：导入/分组/附件/双库一致性均验证通过；EndNote 锁场景验证"只读可跑、写入被拦"
- 插件已实现并安装：`dsh-endnote-tools@1.2.1`（已扁平化为仓库根，不再是 `plugin/` 子目录）
  - bundle patch 插入 `endnote-tools`；`index.js` 注册 8 个工具（status/search/detail/groups/import/attach/cite/sync），全部经 `bridge.py` 单次 JSON 调用
  - 自包含要求：`files` 必须包含 `endnote/`（生成代 `node_modules\dsh-endnote-tools` 是打包副本，不跟随仓库目录）；`config.json` 不入库，安装版改用用户级 `~/.dsh-endnote.json`
  - 安装/升级：`plugin_manager install_bundle` → `<repo-root>`；**改动后必须 `remove_bundle` 再 `install_bundle`**（`set_plugin enabled:true` 不会重新打包，`changed:false`）
  - 安装位置：`%APPDATA%\dsh-desktop\harness\profiles\.generations\live\local+dsh-endnote-tools+<version>+<hash>\...`
  - 桥接实测：真实库只读 status/search/groups/detail/import dry-run/attach dry-run/cite dry-run/sync 全部返回 `{ok:true}`；子代理可见并调用 8 个工具
  - 已知语义：写工具默认 `dry_run=true`，需显式 `dry_run:false`；EndNote 运行时写调用会被拒绝（`--force` 只是跳过进程检测，不解决库锁）

### 实测踩坑与运行时代际（2026-12-09 17:25）

1. **打包代际是快照，不是链接**：`install_bundle` 把 bundle 复制进 `.generations\live\local+dsh-endnote-tools+<ver>+<hash>\node_modules\dsh-endnote-tools`，只带 `files` 列出的内容。第一版 `files` 漏了 `endnote/` 与 `config.json`，于是运行期 `ModuleNotFoundError: No module named 'endnote'`。
2. **改文件后 `set_plugin enabled:true` 不会重新打包**（`changed:false`，仍指向旧 generation）；必须 `remove_bundle` → 改 `version` → `install_bundle`。
3. **安装生效 ≠ 当前会话生效**：profile 的 `package.json` 已改指向 1.1.0，但正在运行的 Host 进程仍用旧 generation 目录（错误栈里是 `...+1.0.0+18ac7b...`）。因此对**当前 live generation 目录**做了同内容热修（补 `bridge.py`/`config.json`/`endnote/`），本会话即刻可用；重启 DSH Desktop 后自动切到正式 1.1.0 生成代。
4. **端到端验证（子代理实测）**：8 个工具可见；`endnote_status` 返回 enl 128/sdb 128、groups 11/7、`write_allowed_now:true`；`endnote_search("Random Forests")` 返回 340/333；`endnote_groups(group_name="NPR")` → group 18、35 条；`endnote_detail(333)` → Breiman 2001。全部 `{ok:true}`。
5. 维护约定：`endnote/` 是唯一源码；插件安装时按 `files` 快照打包，无需再复制。改完 Python 包后 `remove_bundle`+`install_bundle` 升级，并同时在 `package.json` 提升版本号。
