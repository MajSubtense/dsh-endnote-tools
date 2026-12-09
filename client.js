/**
 * Client half of dsh-endnote-tools.
 *
 * Contributes one configuration page in two places:
 * - the plugin row's *configure* page (`plugins.row.config`, key
 *   `dsh-endnote-tools#endnote-tools`), which receives the Host-owned
 *   configuration form and persists through `form.mutate`;
 * - the Settings page (`settings.section`, id `endnote`), which falls back to
 *   this plugin's own Host route (`/dsh-endnote-tools/config`) when no form is
 *   available there.
 *
 * @module dsh-endnote-tools/client
 */

window.__ModuleLoader__.load({
  id: 'dsh-endnote-tools',
  factory(require) {
    const React = require('react')

    const NS = 'dsh-endnote-tools'
    const ROW_KEY = 'dsh-endnote-tools#endnote-tools'
    const CONFIG_ROUTE = '/dsh-endnote-tools/config'
    const PLACEHOLDER = 'D:\\data\\EndNote\\Yuplx-HU.enl'

    const zh = {
      title: 'EndNote 文献库',
      summary: 'EndNote 主库路径',
      section: 'EndNote',
      intro:
        '设置 EndNote 主库（.enl）的绝对路径。留空时自动查找：ENDNOTE_LIB 环境变量 → '
        + '仓库 config.json → ~/.dsh-endnote.json → 当前目录 config.json。保存后生效。',
      label: '库文件路径',
      save: '保存',
      saving: '保存中…',
      saved: '已保存。正在应用新配置…',
      savedFile: '已写入 ~/.dsh-endnote.json；重启 DSH 后生效。',
      rejected: '保存被拒绝：配置只读或校验未通过。',
      failed: '保存失败',
      unavailable: '当前无法保存配置（既没有 Host 配置表单，也无法连接本插件路由）。',
      missingFile: '该路径不存在，请填写 .enl 文件的完整路径。',
    }

    const en = {
      title: 'EndNote library',
      summary: 'EndNote library path',
      section: 'EndNote',
      intro:
        'Absolute path of the EndNote master library (.enl). Leave empty to resolve automatically: '
        + 'ENDNOTE_LIB, the repository config.json, ~/.dsh-endnote.json, then config.json in the '
        + 'current directory. Saving applies the new value.',
      label: 'Library file',
      save: 'Save',
      saving: 'Saving…',
      saved: 'Saved. Applying the new configuration…',
      savedFile: 'Written to ~/.dsh-endnote.json; restart DSH to apply.',
      rejected: 'Save rejected: the configuration is read-only or failed validation.',
      failed: 'Save failed',
      unavailable: 'Configuration cannot be saved (no Host form and the plugin route is unreachable).',
      missingFile: 'That path does not exist; enter the full path of the .enl file.',
    }

    let translate = (key) => zh[key] ?? key

    function formValue(form) {
      const state = form && form.state
      const value = state && state.status === 'ready' && state.value
      return typeof value?.lib === 'string' ? value.lib : ''
    }

    function formWritable(form) {
      const state = form && form.state
      return !!state && state.status === 'ready' && state.writable !== false
    }

    function ConfigPage(props) {
      const { view, form } = props
      const t = typeof props.t === 'function' ? props.t : translate

      const [fallback, setFallback] = React.useState(null)
      const [value, setValue] = React.useState(formValue(form))
      const [saving, setSaving] = React.useState(false)
      const [message, setMessage] = React.useState(null)

      const hasForm = !!form && form.state?.status !== 'loading'
      const usableForm = formWritable(form)

      React.useEffect(() => {
        setValue(formValue(form))
      }, [form && form.state && form.state.status, form && form.state && form.state.value])

      React.useEffect(() => {
        if (hasForm) return undefined
        let cancelled = false
        if (typeof fetch !== 'function') {
          setFallback({ status: 'unavailable' })
          return undefined
        }
        fetch(CONFIG_ROUTE, { credentials: 'same-origin' })
          .then((response) => (response.ok ? response.json() : null))
          .then((payload) => {
            if (cancelled || !payload || payload.ok !== true) return
            setFallback({ status: 'ready', data: payload.data || {} })
            setValue(typeof payload.data?.lib === 'string' ? payload.data.lib : '')
          })
          .catch(() => {
            if (!cancelled) setFallback({ status: 'unavailable' })
          })
        return () => {
          cancelled = true
        }
      }, [hasForm])

      const writable = hasForm ? usableForm : fallback?.status === 'ready'

      if (view === 'summary') {
        const hint = value || '（自动）'
        return React.createElement(
          'span',
          { style: { color: 'var(--dsw-alias-label-secondary)' } },
          `${t('summary')}：${hint}`,
        )
      }

      const save = async () => {
        if (!writable) return
        setSaving(true)
        setMessage(null)
        try {
          if (hasForm) {
            const ok = await form.mutate(
              [{ op: 'set', path: ['lib'], value }],
              form.state?.revision,
            )
            setMessage(ok
              ? { tone: 'ok', text: t('saved') }
              : { tone: 'error', text: t('rejected') })
          } else {
            const response = await fetch(CONFIG_ROUTE, {
              method: 'POST',
              credentials: 'same-origin',
              headers: { 'content-type': 'application/json' },
              body: JSON.stringify({ lib: value }),
            })
            const payload = await response.json().catch(() => null)
            if (response.ok && payload?.ok === true) {
              setMessage(payload.data?.source === 'file'
                ? { tone: 'ok', text: t('savedFile') }
                : { tone: 'ok', text: t('saved') })
            } else {
              setMessage({ tone: 'error', text: `${t('failed')}：${payload?.error || response.status}` })
            }
          }
        } catch (error) {
          setMessage({ tone: 'error', text: `${t('failed')}：${(error && error.message) || String(error)}` })
        } finally {
          setSaving(false)
        }
      }

      const effective = hasForm ? null : fallback?.data?.effective

      const inputStyle = {
        width: '100%',
        boxSizing: 'border-box',
        padding: '6px 8px',
        borderRadius: '6px',
        border: '1px solid var(--dsw-alias-border-l2)',
        background: 'var(--dsw-alias-bg-layer-1)',
        color: 'var(--dsw-alias-label-primary)',
        font: 'inherit',
      }
      const buttonStyle = {
        padding: '6px 14px',
        borderRadius: '6px',
        border: '1px solid var(--dsw-alias-border-l1)',
        background: 'var(--dsw-alias-bg-layer-2)',
        color: 'var(--dsw-alias-label-primary)',
        font: 'inherit',
        cursor: writable && !saving ? 'pointer' : 'default',
        opacity: writable && !saving ? 1 : 0.6,
      }
      const messageColor = message && message.tone === 'ok'
        ? 'var(--dsw-alias-state-success-primary)'
        : 'var(--dsw-alias-state-error-primary)'

      return React.createElement(
        'div',
        { style: { display: 'flex', flexDirection: 'column', gap: '10px', maxWidth: '560px' } },
        React.createElement(
          'div',
          { style: { fontSize: '14px', fontWeight: 600, color: 'var(--dsw-alias-label-primary)' } },
          t('title'),
        ),
        React.createElement(
          'p',
          { style: { margin: 0, fontSize: '12px', lineHeight: 1.6, color: 'var(--dsw-alias-label-secondary)' } },
          t('intro'),
        ),
        writable
          ? null
          : React.createElement(
            'p',
            { style: { margin: 0, fontSize: '12px', color: 'var(--dsw-alias-state-warn-primary)' } },
            t('unavailable'),
          ),
        hasForm || fallback?.status === 'ready'
          ? React.createElement(
            'label',
            { style: { display: 'flex', flexDirection: 'column', gap: '6px', fontSize: '12px', color: 'var(--dsw-alias-label-primary)' } },
            t('label'),
            React.createElement('input', {
              type: 'text',
              value,
              placeholder: PLACEHOLDER,
              disabled: !writable || saving,
              spellCheck: false,
              style: inputStyle,
              onChange: (event) => setValue(event.target.value),
            }),
          )
          : null,
        effective
          ? React.createElement(
            'p',
            { style: { margin: 0, fontSize: '12px', color: 'var(--dsw-alias-label-secondary)' } },
            `当前生效：${effective}${fallback?.data?.exists === false ? '（文件不存在）' : ''}`,
          )
          : null,
        React.createElement(
          'div',
          { style: { display: 'flex', alignItems: 'center', gap: '10px' } },
          React.createElement(
            'button',
            { type: 'button', onClick: save, disabled: !writable || saving, style: buttonStyle },
            saving ? t('saving') : t('save'),
          ),
          message
            ? React.createElement('span', { style: { fontSize: '12px', color: messageColor } }, message.text)
            : null,
        ),
      )
    }

    return {
      inject: ['slots'],
      apply(ctx) {
        const locale = ctx.get('locale')
        if (locale) {
          for (const [name, dict] of [['zh', zh], ['en', en]]) {
            ctx.effect(() => locale.register(NS, name, dict))
          }
          try {
            const bound = locale.bind(NS)
            if (typeof bound === 'function') translate = bound
          } catch {
            // keep the zh dictionary as fallback
          }
        }
        ctx.slots.inject('plugins.row.config', () => ctx.slots.register(
          { name: 'plugins.row.config', key: ROW_KEY, locale: NS },
          ConfigPage,
        ))
        ctx.slots.inject('settings.section', () => ctx.slots.register(
          {
            name: 'settings.section',
            id: 'endnote',
            order: 80,
            label: () => 'EndNote',
            locale: NS,
          },
          ConfigPage,
        ))
      },
    }
  },
})