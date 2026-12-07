import { expect, mock, test } from 'claude-code/testing'

const CHUNK = 4 * 1024 * 1024
const PATH = '/log/session.jsonl'
// A local time, so the date and clock in the drawing are known in any zone.
const AT = new Date(2026, 0, 2, 12, 34, 56)

const row = (uuid: string, extra: object) => JSON.stringify({ uuid, timestamp: AT.toISOString(), ...extra })

// session.start reads the transcript through $.session.info(), as a session does at launch
// (new, --resume, --continue or a fork). A test cannot stand for core's answer to a load.
const START = { cwd: '/w', surface: 'terminal', isInteractive: true } as const

const PROMPT = '11111111-1111-1111-1111-111111111111'
const REPLY = '22222222-2222-2222-2222-222222222222'
const QUEUED = '33333333-3333-3333-3333-333333333333'

// Past two reads, with one row cut by the first read's edge.
const filler = JSON.stringify({ type: 'system', text: 'x'.repeat(CHUNK - 60) })
const LOG = [
  filler,
  row(PROMPT, { type: 'user' }),
  JSON.stringify({ type: 'system', text: 'x'.repeat(CHUNK) }),
  row(REPLY, { type: 'assistant' }),
  row(QUEUED, { type: 'attachment', attachment: { type: 'queued_command' } }),
].join('\n')

const user = (requestId: string) =>
  ({
    plugin: 'show-message-times',
    surface: 'terminal',
    component: 'UserMessage',
    requestId,
    props: { text: 'hi', origin: { kind: 'composer' }, isExpanded: false },
  }) as const

function world(on: any, isThere: () => boolean) {
  on('fs.stat', () => (isThere() ? { value: { kind: 'file', size: LOG.length, isLink: false } } : { deny: 'ENOENT' }))
  on('fs.read', (_: unknown, e: any) => ({ value: LOG.slice(e.offset ?? 0, (e.offset ?? 0) + (e.length ?? LOG.length)) }))
  on('session.info', () => ({ value: { transcriptPath: PATH } }))
  on('session.start', (_: unknown, e: any) => ({ cwd: e.cwd }))
  on('command.register', () => ({ value: undefined }) as any)
  on('store.get', () => ({ value: undefined }))
  on('turn.complete', () => ({ text: 'done' }))
}

const shows = async ($: any, id: string) => {
  const ui = await $.ui.mount(user(id))
  const found = await ui.find({ type: 'Text', text: '01/02 12:34 \u25c2' })
  await ui.unmount()
  return found !== undefined
}

test('times are read back from a log over 4 MiB', async ($, on) => {
  const clock = mock.clock(on, { now: AT.getTime() })
  world(on, () => true)
  await $.session.start(START)
  await clock.settle()

  for (const id of [PROMPT, REPLY, QUEUED]) expect(await shows($, id)).toBe(true)
  // A prompt with several blocks is drawn under a derived id.
  expect(await shows($, PROMPT.slice(0, 24) + '000000000001')).toBe(true)
  expect(await shows($, '99999999-9999-9999-9999-999999999999')).toBe(false)
})

test('a log not there yet is read when the turn is done', async ($, on) => {
  const clock = mock.clock(on, { now: AT.getTime() })
  let isThere = false
  world(on, () => isThere)
  await $.session.start(START)
  await clock.settle()
  expect(await shows($, REPLY)).toBe(false)

  isThere = true
  await $.turn.complete({ answer: 'done', durationMs: 1 } as any)
  await clock.settle()
  expect(await shows($, REPLY)).toBe(true)
})

const PICKER = {
  plugin: 'show-message-times',
  surface: 'terminal',
  component: 'Pane',
  requestId: 'time-style',
  props: { title: 'Message time color', isFocused: true, bodyColumns: 44, placement: 'dock', scroll: { offset: 0, bodyRows: 30 }, view: {} },
} as const

test('a picked color repaints at once, and only Apply keeps it', async ($, on) => {
  const clock = mock.clock(on, { now: AT.getTime() })
  world(on, () => true)
  let kept: unknown
  on('store.set', (_: unknown, e: any) => ((kept = e.value), { value: undefined }))
  on('ui.close', () => ({ value: undefined }) as any)
  await $.session.start(START)
  await clock.settle()

  const color = async () => {
    const ui = await $.ui.mount(user(PROMPT))
    const found = await ui.find({ type: 'Text', text: '01/02 12:34 \u25c2' })
    await ui.unmount()
    return found?.props.color
  }

  const pane = await $.ui.mount(PICKER)
  await pane.press({ key: '#feca57' })
  expect(await color()).toBe('#feca57')
  await pane.press({ key: 'cancel' })
  expect(await color()).toBe('#66a80f')
  expect(kept).toBeUndefined()

  await pane.press({ key: 'for-mine' })
  await pane.input({ key: 'hex', text: 'ABCDEF' })
  await pane.press({ key: 'apply' })
  expect(await color()).toBe('#abcdef')
  expect(kept).toEqual({ mine: '#abcdef', claude: '#1f5f6b', italic: false })
  await pane.unmount()
})

test('a prompt typed during a turn shows its time while it waits', async ($, on) => {
  on('prompt.submit', (_: unknown, e: any) => ({ text: e.text }) as any)
  const drawn = async () => {
    const ui = await $.ui.mount(user('88888888-8888-8888-8888-888888888888'))
    const found = await ui.find({ type: 'Text', text: /^\d\d\/\d\d \d\d:\d\d \u25c2$/ })
    await ui.unmount()
    return found !== undefined
  }
  expect(await drawn()).toBe(false)
  await $.prompt.submit({ text: 'hi', turnId: 't1', wait: false, origin: { kind: 'composer' } } as any)
  expect(await drawn()).toBe(true)
})
