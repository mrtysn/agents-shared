// Draws a time at the right edge above each message row. Screen only: rows pass through
// unchanged, nothing is stored, and the model is told nothing.

import type { EngineInterface, Register, RenderInput, RenderNode } from 'claude-code'

// $.fs.read answers at most this many bytes a call.
const CHUNK = 4 * 1024 * 1024

type Look = { mine: string; claude: string; italic: boolean }
type Target = 'mine' | 'claude' | 'both'
const PANE = 'time-style'
const START: Look = { mine: '#66a80f', claude: '#1f5f6b', italic: false }
/** What the rows are drawn with, and the last applied look Cancel returns to. */
let look: Look = START
let applied: Look = START
let target: Target = 'both'
let problem = ''

// Theme keys first (they follow the theme), then fixed colors, light to deep.
const THEME: [name: string, color: string][] = [['grey', 'inactive'], ['orange', 'claude'], ['blue', 'suggestion'], ['green', 'success'], ['yellow', 'warning']]
const SWATCHES = [
  ['#ff6b6b', '#ff9f43', '#feca57', '#a3e635', '#34d399', '#22d3ee', '#60a5fa', '#a78bfa', '#f472b6', '#ffffff'],
  ['#e03131', '#e8590c', '#f08c00', '#66a80f', '#099268', '#0c8599', '#1971c2', '#6741d9', '#c2255c', '#adb5bd'],
  ['#862e2e', '#8a4b20', '#8a6d1d', '#4d6b1f', '#1f6b52', '#1f5f6b', '#274c77', '#4b3a8a', '#7a2e52', '#5c636a'],
]

/** `#rrggbb` from what was typed, or undefined. */
const hex = (typed: string) => /^#?([0-9a-f]{6})$/i.exec(typed.trim())?.[1]?.toLowerCase().replace(/^/, '#')

const painted = (color: string): Look =>
  target === 'both' ? { ...look, mine: color, claude: color } : { ...look, [target]: color }

function readLook(stored: unknown): Look {
  const o = (stored ?? {}) as Partial<Look>
  return {
    mine: typeof o.mine === 'string' ? o.mine : START.mine,
    claude: typeof o.claude === 'string' ? o.claude : START.claude,
    italic: o.italic === true,
  }
}

/** Row uuid, or its first 24 characters → epoch ms. */
const times = new Map<string, number>()
// A prompt with several blocks (text and an image) draws each under an id that
// keeps only the first 24 characters of its row's uuid.
const stem = (id: string) => id.slice(0, 24)
/** Text of a prompt typed while a turn ran → when it was typed. */
const waiting = new Map<string, number>()
/** A fork's history is not on disk until its first turn is done: read it then. */
let unread = false

/** Month/day and 24-hour local time, then a left-pointing mark: 12/05 09:47 ◂ */
function stamp(t: number): string {
  const d = new Date(t)
  const two = (n: number) => String(n).padStart(2, '0')
  return `${two(d.getMonth() + 1)}/${two(d.getDate())} ${two(d.getHours())}:${two(d.getMinutes())} \u25c2`
}

function note(uuid: string, t: number) {
  if (times.has(uuid)) return
  times.set(uuid, t)
  times.set(stem(uuid), t)
}

const timeOf = (id: string) => times.get(id) ?? times.get(stem(id))

/** A message sent while a turn runs is stored as this attachment, not as a user row. */
const isMessage = (type: string, name: string | undefined) =>
  type === 'user' || type === 'assistant' || (type === 'attachment' && name === 'queued_command')

/** When each tool call was answered, under `r:<tool_use id>`. */
function noteResults(content: unknown, t: number) {
  if (!Array.isArray(content)) return
  for (const block of content)
    if (block?.type === 'tool_result' && !times.has('r:' + block.tool_use_id)) times.set('r:' + block.tool_use_id, t)
}

function keep(line: string) {
  if (!line.includes('"timestamp"')) return
  try {
    const row = JSON.parse(line)
    if (!isMessage(row.type, row.attachment?.type)) return
    const t = Date.parse(row.timestamp)
    if (typeof row.uuid !== 'string' || !Number.isFinite(t)) return
    note(row.uuid, t)
    noteResults(row.message?.content, t)
  } catch {}
}

function readSoon($: EngineInterface, path: string | undefined) {
  $.clock.after(0, () => {
    readBack($, path).then(
      () => (unread = false),
      () => (unread = true),
    )
  })
}

/** Reads the times of earlier rows from the session's transcript. */
async function readBack($: EngineInterface, path: string | undefined) {
  const file = path ?? (await $.session.info()).transcriptPath
  const { size } = await $.fs.stat(file)
  let rest = ''
  for (let offset = 0; offset < size; offset += CHUNK) {
    const lines = (rest + (await $.fs.read(file, { offset, length: CHUNK }))).split('\n')
    rest = lines.pop() ?? ''
    lines.forEach(keep)
  }
  keep(rest)
  $.ui.invalidate('ui.render')
}

async function withTime($: EngineInterface, e: RenderInput, theirs: RenderNode, t: number, whose: 'mine' | 'claude') {
  const { Box, Text } = $.ui.resolve(e)
  // The time takes a line of the layout, and Claude Code's row, which opens with
  // a blank line, is pulled up so that blank line is the one the time is on.
  // (A Box positioned over the row stays on screen as the row scrolls off, and a
  // column beside it narrows the row, which breaks tables.)
  return Box({
    flexDirection: 'column',
    marginTop: 1,
    children: [
      Box({ justifyContent: 'flex-end', children: [Text({ color: look[whose], italic: look.italic, children: [stamp(t)] })] }),
      Box({ flexDirection: 'column', marginTop: -1, children: [theirs] }),
    ],
  })
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'time-style',
      description: 'Pick the color of message times (show-message-times)',
      immediate: true,
    })
    applied = look = readLook(await $.store.get('look'))
    readSoon($, undefined)
    return next(e)
  })

  on('command.run', { command: 'time-style' }, async $ => {
    problem = ''
    await $.ui.open({ id: PANE, title: 'Message time color' })
    // No text: a command's output is kept in the transcript, where the model reads it.
    return {}
  })

  // The picker. Every pick repaints the times at once; only Apply keeps it.
  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Button, Input } = $.ui.resolve(e) as any
    const set = (next: Look) => {
      look = next
      problem = ''
      $.ui.invalidate('ui.render')
    }
    const aim = (to: Target) => {
      target = to
      $.ui.invalidate('ui.render')
    }
    const row = (children: unknown[]) => Box({ flexDirection: 'row', columnGap: 1, flexWrap: 'wrap', children })
    const tab = (to: Target, label: string) =>
      Button({ key: 'for-' + to, label: (target === to ? '\u25cf ' : '\u25cb ') + label, plain: true, onPress: () => aim(to) })
    const block = (color: string) =>
      Button({ key: color, plain: true, onPress: () => set(painted(color)), children: [Text({ color, children: ['\u2588\u2588'] })] })
    const sample = (whose: 'mine' | 'claude', who: string) =>
      Box({
        flexDirection: 'row',
        columnGap: 1,
        children: [Text({ color: look[whose], italic: look.italic, children: [stamp(Date.now())] }), Text({ dimColor: true, children: [`${who} ${look[whose]}`] })],
      })
    return Box({
      flexDirection: 'column',
      rowGap: 1,
      children: [
        row([tab('mine', 'Yours'), tab('claude', "Claude's"), tab('both', 'Both')]),
        row(THEME.map(([name, color]) =>
          Button({ key: color, plain: true, onPress: () => set(painted(color)), children: [Text({ color, children: ['\u2588\u2588 ' + name] })] }),
        )),
        Box({ flexDirection: 'column', children: SWATCHES.map(line => row(line.map(block))) }),
        Input({
          key: 'hex',
          label: 'Hex',
          placeholder: '#ffcc00',
          submitLabel: 'try',
          onSubmit: (typed: string) => {
            const color = hex(typed)
            if (color) return set(painted(color))
            problem = 'Six hex digits, like #ffcc00.'
            $.ui.invalidate('ui.render')
          },
        }),
        ...(problem ? [Text({ color: 'error', children: [problem] })] : []),
        Button({ key: 'italic', label: (look.italic ? '[x]' : '[ ]') + ' italic', plain: true, onPress: () => set({ ...look, italic: !look.italic }) }),
        Box({ flexDirection: 'column', children: [sample('mine', 'yours'), sample('claude', "Claude's")] }),
        row([
          Button({
            key: 'apply',
            label: 'Apply',
            variant: 'primary',
            onPress: async () => {
              applied = look
              await $.store.set('look', look)
              await $.ui.close({ id: PANE })
            },
          }),
          Button({
            key: 'cancel',
            label: 'Cancel',
            onPress: async () => {
              set(applied)
              await $.ui.close({ id: PANE })
            },
          }),
        ]),
      ],
    })
  })

  // Closed any other way, an unapplied pick is dropped.
  on('ui.close', ($, e, next) => {
    if (e.id === PANE && look !== applied) {
      look = applied
      $.ui.invalidate('ui.render')
    }
    return next(e)
  }).catch(($, e, next) => next(e))

  // /resume, /clear, /branch and /rewind swap the conversation in this process without
  // a new session.start: read the times again from the transcript now bound. (Not
  // classic.SessionStart: an organization's security mod sends it on past personal mods.)
  on('session.load', async ($, e, next) => {
    const done = await next(e)
    if (done.id !== undefined) readSoon($, undefined)
    return done
  }).catch(($, e, next) => (next.called ? next(e) : { skip: 'show-message-times failed' }))

  // A waiting prompt's row has an id that is in no log: it is known by its text.
  on('prompt.submit', ($, e, next) => {
    if (e.turnId !== undefined && e.origin.kind === 'composer') waiting.set(e.text, Date.now())
    return next(e)
  }).catch(($, e, next) => next(e))

  // Only the rows that are messages or answers. Under an organization's security mod,
  // attachment, hook-context and compaction rows are sent on past personal mods, and a
  // hook that stands on them raises "its session.append hook was skipped" each session.
  on('session.append', { door: ['prompt', 'response', 'delivery', 'tool-result'] }, ($, e, next) => {
    if (!e.agentId && isMessage(e.message.type, e.message.name)) {
      note(e.uuid, Date.now())
      noteResults(e.message.content, Date.now())
    }
    return next(e)
  }).catch(($, e, next) => next(e))

  on('turn.complete', async ($, e, next) => {
    const done = await next(e)
    if (unread && !e.agentId) readSoon($, undefined)
    return done
  }).catch(($, e, next) => next(e))

  on('ui.render', { component: 'UserMessage' }, async ($, e, next) => {
    // A prompt is first drawn under this id, before its row is saved.
    const t = timeOf(e.requestId) ?? (e.requestId === 'placeholder' ? Date.now() : waiting.get(e.props.text))
    const theirs = await next(e)
    return t === undefined ? theirs : withTime($, e, theirs, t, e.props.origin.kind === 'composer' ? 'mine' : 'claude')
  })

  on('ui.render', { component: 'AssistantMessage' }, async ($, e, next) => {
    const t = timeOf(e.requestId)
    const theirs = await next(e)
    return t === undefined ? theirs : withTime($, e, theirs, t, 'claude')
  })

  // Your answers to Claude's questions are drawn as that tool's result.
  on('ui.render', { component: 'ToolResult' }, async ($, e, next) => {
    const t = e.props.tool === 'AskUserQuestion' ? times.get('r:' + e.props.tool_use_id) : undefined
    const theirs = await next(e)
    return t === undefined ? theirs : withTime($, e, theirs, t, 'mine')
  })
}
