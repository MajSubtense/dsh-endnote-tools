/**
 * EndNote tools for DSH agents (Host plugin; a small client page configures
 * the EndNote library path on the plugin row of the DSH plugin manager).
 *
 * Registers model-facing tools that operate on the user's EndNote library
 * (`*.enl` + `sdb.eni`). Every tool spawns `bridge.py` with the local Python
 * package at `<package-root>/endnote`, exchanges one JSON request/response over
 * stdio, and returns the structured result to the model.
 *
 * The tools appear in every Agent that composes this plugin, so an agent uses
 * them on its own whenever a task needs the user's EndNote library.
 *
 * @module dsh-endnote-tools
 */

import { spawn } from 'node:child_process'
import Schema from '@deepseek-ai/schemastery'
import { existsSync } from 'node:fs'
import { readFile, writeFile } from 'node:fs/promises'
import { homedir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

export const name = 'endnote-tools'
export const inject = ['tools']

/**
 * Plugin configuration rendered on the plugin row (client.js) and validated
 * here by the DSH configuration editor.
 */
export const Config = Schema.object({
  lib: Schema.string()
    .default('')
    .description(
      'EndNote 主库（.enl）的绝对路径。留空则自动查找：ENDNOTE_LIB 环境变量 → '
      + '仓库 config.json → ~/.dsh-endnote.json → 当前目录 config.json。',
    ),
})

/** Library path from the plugin config; empty means "resolve automatically". */
let LIB = ''

const HERE = dirname(fileURLToPath(import.meta.url))
const BRIDGE = join(HERE, 'bridge.py')
const PACKAGE_ROOT =
  process.env.ENDNOTE_HOME || process.env.ENDNOTE_SKILL_DIR || HERE

/** Python interpreters tried in order; the first existing one wins. */
function pythonExecutable() {
  const candidates = [process.env.ENDNOTE_PYTHON, 'python', 'python3']
  for (const candidate of candidates) {
    if (!candidate) continue
    if (candidate === 'python') return candidate
    if (existsSync(candidate)) return candidate
  }
  return 'python'
}

const PYTHON = pythonExecutable()

/**
 * Run one bridge call.
 * @param {string} command bridge command name
 * @param {object} args command arguments
 * @param {{timeoutMs?: number, signal?: AbortSignal}} options
 * @returns {Promise<object>} parsed `data` from the bridge envelope
 */
function callBridge(command, args, options = {}) {
  const timeoutMs = options.timeoutMs ?? 60000
  const signal = options.signal
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new Error('EndNote bridge cancelled'))
      return
    }
    const child = spawn(PYTHON, [BRIDGE, command], {
      cwd: HERE,
      env: {
        ...process.env,
        PYTHONUTF8: '1',
        PYTHONIOENCODING: 'utf-8',
        PYTHONDONTWRITEBYTECODE: '1',
        ...(LIB ? { ENDNOTE_LIB: LIB } : {}),
        ...(process.env.ENDNOTE_HOME || process.env.ENDNOTE_SKILL_DIR
          ? {}
          : { ENDNOTE_HOME: PACKAGE_ROOT }),
      },
      windowsHide: true,
      stdio: ['pipe', 'pipe', 'pipe'],
    })

    let stdout = ''
    let stderr = ''
    let settled = false
    const finish = (error, value) => {
      if (settled) return
      settled = true
      clearTimeout(timer)
      signal?.removeEventListener?.('abort', onAbort)
      if (error) reject(error)
      else resolve(value)
    }
    const timer = setTimeout(() => {
      child.kill()
      finish(new Error(`EndNote bridge timed out after ${timeoutMs} ms (${command})`))
    }, timeoutMs)
    const onAbort = () => {
      child.kill()
      finish(new Error('EndNote bridge cancelled'))
    }
    signal?.addEventListener?.('abort', onAbort, { once: true })

    child.stdout.setEncoding('utf8')
    child.stdout.on('data', (chunk) => { stdout += chunk })
    child.stderr.setEncoding('utf8')
    child.stderr.on('data', (chunk) => { stderr += chunk })
    child.on('error', (error) => finish(error))
    child.on('close', (code) => {
      const line = stdout.trim().split(/\r?\n/).filter(Boolean).pop()
      let envelope
      try {
        envelope = line ? JSON.parse(line) : undefined
      } catch {
        envelope = undefined
      }
      if (!envelope) {
        const tail = (stderr || stdout).slice(-1200)
        finish(new Error(`EndNote bridge returned no JSON (exit ${code}): ${tail}`))
        return
      }
      if (!envelope.ok) {
        finish(new Error(envelope.error || 'EndNote bridge failed'))
        return
      }
      finish(undefined, envelope.data)
    })

    child.stdin.end(JSON.stringify({ command, args }))
  })
}

/** Deterministic model content for a structured tool value. */
function renderValue(_args, value) {
  return [{ type: 'text', text: JSON.stringify(value, null, 2) }]
}

/** Tool definition factory with Host-compatible defaults. */
function defineTool(definition) {
  return {
    output: { schema: { type: 'object', additionalProperties: true }, render: renderValue },
    timeoutMs: 60000,
    isConcurrencySafe: () => true,
    ...definition,
  }
}

const LIB_HELP = 'EndNote master library path ending in .enl. Omit to use the configured library (skill config.json or ENDNOTE_LIB).'

const TOOLS = [
  defineTool({
    name: 'endnote_status',
    description:
      'Inspect the user\'s EndNote library: resolved library paths, record/group/attachment '
      + 'counts in both the .enl master and the sdb.eni copy, whether EndNote is currently '
      + 'running, whether writes are safe right now, and warnings. Call this before any '
      + 'EndNote write, and whenever the user asks about their library, its health, or how '
      + 'many references/PDFs it holds.',
    parameters: { lib: { type: 'string', description: LIB_HELP } },
    execute: (args, exec) => callBridge('status', args, { signal: exec?.signal }),
  }),
  defineTool({
    name: 'endnote_search',
    description:
      'Search the user\'s EndNote reference library by title, author, year, keywords or '
      + 'abstract. Use whenever a task needs the user\'s stored references — finding a paper, '
      + 'checking whether a reference exists, building a citation list — and before '
      + 'detail/attach/cite calls, because EndNote record ids must come from this library, '
      + 'never from guesswork.',
    parameters: {
      query: { type: 'string', required: true, description: 'Search text.' },
      field: {
        type: 'string',
        enum: ['all', 'title', 'author', 'year', 'keywords', 'abstract'],
        description: 'Field to search; defaults to all.',
      },
      limit: { type: 'integer', description: 'Maximum hits to return, 1-200; defaults to 10.' },
      lib: { type: 'string', description: LIB_HELP },
    },
    execute: (args, exec) => callBridge('search', args, { signal: exec?.signal }),
  }),
  defineTool({
    name: 'endnote_detail',
    description:
      'Read one EndNote record by id: every stored field, abstract, DOI/PMID, and the PDF '
      + 'attachment paths. Omit the abstract field unless the task needs it. Use after '
      + 'endnote_search when the full metadata matters.',
    parameters: {
      id: { type: 'integer', required: true, description: 'EndNote record id (refs.id).' },
      lib: { type: 'string', description: LIB_HELP },
    },
    execute: (args, exec) => callBridge('detail', args, { signal: exec?.signal }),
  }),
  defineTool({
    name: 'endnote_groups',
    description:
      'List the user\'s EndNote groups with member counts, or resolve one group by id/name to '
      + 'its member records with titles. Use when the task is about a collection, such as the '
      + 'reference group of one paper, rather than a keyword search.',
    parameters: {
      group_id: { type: 'integer', description: 'Group id to resolve; omit to list all groups.' },
      group_name: { type: 'string', description: 'Group name to resolve when id is unknown.' },
      with_members: { type: 'boolean', description: 'Include member ids when listing all groups; defaults to false.' },
      lib: { type: 'string', description: LIB_HELP },
    },
    execute: (args, exec) => callBridge('groups', args, { signal: exec?.signal }),
  }),
  defineTool({
    name: 'endnote_import',
    description:
      'Add references to the user\'s EndNote library, optionally with a PDF per reference and '
      + 'optionally into a group. Each paper needs authors, year and title; doi/journal/'
      + 'volume/pages/abstract/keywords are optional. Duplicate DOI or title is skipped by '
      + 'default. dry_run defaults to true and returns the plan (new ids, duplicates) without '
      + 'writing; pass dry_run=false to commit. Refuses to write while EndNote is running.',
    parameters: {
      papers: {
        type: 'array',
        required: true,
        description: 'Papers to import. Each item: {authors, year, title, doi?, journal?, volume?, pages?, abstract?, keywords?, pdf?}.',
        items: {
          type: 'object',
          properties: {
            authors: { type: 'array', items: { type: 'string' }, required: true },
            year: { type: 'string', required: true },
            title: { type: 'string', required: true },
            doi: { type: 'string' },
            journal: { type: 'string' },
            volume: { type: 'string' },
            pages: { type: 'string' },
            abstract: { type: 'string' },
            keywords: { type: 'string' },
            pdf: { type: 'string', description: 'Absolute PDF path.' },
          },
        },
      },
      group_id: { type: 'integer', description: 'Optional group id to add the new records to.' },
      group_name: { type: 'string', description: 'Optional group name when the id is unknown.' },
      pdf_dir: { type: 'string', description: 'Directory that relative pdf paths are resolved against.' },
      dry_run: { type: 'boolean', description: 'Defaults to true (plan only). Set false to write.' },
      force: { type: 'boolean', description: 'Bypass the EndNote-running guard; risky, default false.' },
      lib: { type: 'string', description: LIB_HELP },
    },
    isConcurrencySafe: () => false,
    timeoutMs: 180000,
    execute: (args, exec) => callBridge('import', args, { signal: exec?.signal, timeoutMs: 180000 }),
  }),
  defineTool({
    name: 'endnote_attach',
    description:
      'Attach a PDF file to an existing EndNote record. Appends to the record\'s attachment '
      + 'list by default (file_pos 0..n); replace=true overwrites the first attachment. '
      + 'dry_run defaults to true. Refuses to write while EndNote is running.',
    parameters: {
      id: { type: 'integer', required: true, description: 'EndNote record id.' },
      pdf: { type: 'string', required: true, description: 'Absolute PDF path.' },
      replace: { type: 'boolean', description: 'Replace the first attachment instead of appending; default false.' },
      dry_run: { type: 'boolean', description: 'Defaults to true (plan only). Set false to write.' },
      force: { type: 'boolean', description: 'Bypass the EndNote-running guard; default false.' },
      lib: { type: 'string', description: LIB_HELP },
    },
    isConcurrencySafe: () => false,
    execute: (args, exec) => callBridge('attach', args, { signal: exec?.signal }),
  }),
  defineTool({
    name: 'endnote_cite_docx',
    description:
      'Convert numeric citations like [12] or [3-5] in a Word .docx (text before the '
      + 'REFERENCES heading) into EndNote temporary citations {Author, Year #RecID}, using a '
      + 'mapping built automatically from a Markdown reference list or a mapping JSON. '
      + 'dry_run defaults to true and reports replacements. The user then formats them in '
      + 'Word with EndNote. Use for repairing or rebuilding citations in the user\'s papers.',
    parameters: {
      docx: { type: 'string', required: true, description: 'Absolute path to the .docx to convert.' },
      refs_md: { type: 'string', description: 'Markdown file whose numbered reference list supplies the mapping (e.g. md/12_References.md).' },
      map_json: { type: 'string', description: 'Prebuilt mapping JSON when refs_md is unavailable.' },
      dry_run: { type: 'boolean', description: 'Defaults to true (report only). Set false to write the docx.' },
      lib: { type: 'string', description: LIB_HELP },
    },
    isConcurrencySafe: () => false,
    timeoutMs: 120000,
    execute: (args, exec) => callBridge('cite', args, { signal: exec?.signal, timeoutMs: 120000 }),
  }),
  defineTool({
    name: 'endnote_sync',
    description:
      'Compare the EndNote master library (.enl) with its sdb.eni copy, or copy one direction '
      + 'in a transaction with backups. direction=check (default) only reports differences; '
      + 'enl2sdb or sdb2enl writes. dry_run defaults to true. Use when records or groups look '
      + 'inconsistent between EndNote and the database.',
    parameters: {
      direction: {
        type: 'string',
        enum: ['check', 'enl2sdb', 'sdb2enl'],
        description: 'check reports; other values copy. Defaults to check.',
      },
      dry_run: { type: 'boolean', description: 'Defaults to true for the copy directions.' },
      force: { type: 'boolean', description: 'Bypass the EndNote-running guard; default false.' },
      lib: { type: 'string', description: LIB_HELP },
    },
    isConcurrencySafe: () => false,
    execute: (args, exec) => callBridge('sync', args, { signal: exec?.signal }),
  }),
]

/** Web route the settings page uses when no Host-owned config form is available. */
const CONFIG_ROUTE = '/dsh-endnote-tools/config'
const USER_CONFIG_FILE = join(homedir(), '.dsh-endnote.json')

function sendJson(res, status, payload) {
  res.writeHead(status, {
    'content-type': 'application/json; charset=utf-8',
    'cache-control': 'no-store',
  })
  res.end(JSON.stringify(payload))
}

async function readJsonBody(req) {
  const chunks = []
  for await (const chunk of req) chunks.push(chunk)
  const text = Buffer.concat(chunks).toString('utf8').trim()
  return text ? JSON.parse(text) : {}
}

async function userConfigLib() {
  try {
    const parsed = JSON.parse(await readFile(USER_CONFIG_FILE, 'utf8'))
    return typeof parsed?.lib === 'string' ? parsed.lib : ''
  } catch {
    return ''
  }
}

async function saveUserConfig(lib) {
  let current = {}
  try {
    current = JSON.parse(await readFile(USER_CONFIG_FILE, 'utf8')) || {}
  } catch {
    current = {}
  }
  await writeFile(
    USER_CONFIG_FILE,
    `${JSON.stringify({ ...current, lib }, null, 2)}\n`,
    'utf8',
  )
}

async function handleConfigRequest(ctx, req, res) {
  try {
    if (req.method === 'GET' || req.method === 'HEAD') {
      const effective = LIB || (await userConfigLib())
      sendJson(res, 200, {
        ok: true,
        data: {
          lib: LIB,
          effective,
          exists: effective ? existsSync(effective) : false,
        },
      })
      return
    }
    if (req.method !== 'POST') {
      sendJson(res, 405, { ok: false, error: 'method not allowed' })
      return
    }

    const body = await readJsonBody(req)
    const lib = typeof body?.lib === 'string' ? body.lib.trim() : ''
    if (lib && !existsSync(lib)) {
      sendJson(res, 400, { ok: false, error: `file not found: ${lib}` })
      return
    }

    // Preferred path: the profile row config, persisted through the Loader.
    const editor = ctx.get('configEditor')
    const entry = ctx.fiber?.entry
    if (editor && entry && typeof editor.edit === 'function') {
      await editor.edit(entry, current => ({ ...current, lib }))
      LIB = lib
      sendJson(res, 200, { ok: true, data: { lib, source: 'config' } })
      return
    }

    // Fallback: the same user-level file the bridge resolves after the env var.
    await saveUserConfig(lib)
    sendJson(res, 200, { ok: true, data: { lib, source: 'file' } })
  } catch (error) {
    sendJson(res, 400, { ok: false, error: (error && error.message) || String(error) })
  }
}

function registerConfigRoute(ctx) {
  // The browser carrier may still be activating when this plugin starts, so
  // retry until the service is available instead of silently skipping the route.
  ctx.effect(() => {
    let disposeRoute
    let timer
    const attempt = () => {
      if (disposeRoute) return
      const webServer = ctx.get('webServer')
      if (!webServer || typeof webServer.register !== 'function') return
      try {
        disposeRoute = webServer.register({
          kind: 'exact',
          path: CONFIG_ROUTE,
          handler: (req, res) => handleConfigRequest(ctx, req, res),
        })
        if (timer) {
          clearInterval(timer)
          timer = undefined
        }
      } catch {
        // A duplicate or a not-yet-settled composition: retry on the next tick.
      }
    }
    attempt()
    if (!disposeRoute) timer = setInterval(attempt, 250)
    return () => {
      if (timer) clearInterval(timer)
      if (disposeRoute) disposeRoute()
    }
  })
}

export function apply(ctx, config) {
  LIB = typeof config?.lib === 'string' ? config.lib : ''
  for (const tool of TOOLS) {
    ctx.effect(() => ctx.tools.register(tool))
  }
  registerConfigRoute(ctx)
}
