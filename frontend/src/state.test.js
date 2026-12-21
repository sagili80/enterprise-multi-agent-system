import assert from 'node:assert/strict'
import test from 'node:test'
import { parseSSE, runTask } from './api.js'
import { agentStatus, initialState, reducer } from './state.js'

const apply = (actions, state = initialState) => actions.reduce(reducer, state)
const status = (value) => ({ type: 'agent_status', agent: 'coding_agent', thread_id: 't1', status: value })
const report = (text) => ({ type: 'report', agent: 'coding_agent', text })

test('keeps a partial SSE frame for the next chunk', () => {
  const first = parseSSE('data: {"type":"done"}\n\ndata: {"ty')
  assert.deepEqual(first.messages, [{ type: 'done' }])
  assert.deepEqual(parseSSE(first.rest + 'pe":"x"}\n\n').messages, [{ type: 'x' }])
})

test('tracks delegation status and keeps done after archiving', () => {
  const running = apply([{ type: 'start', prompt: 'p' }, status('running')])
  assert.equal(agentStatus(running, 'coding_agent'), 'running')
  assert.equal(agentStatus(running, 'testing_agent'), 'idle')
  const finished = apply([status('done'), status('stopped')], running)
  assert.equal(agentStatus(finished, 'coding_agent'), 'done')
})

test('does not show an agent as running after the run ends', () => {
  const state = apply([{ type: 'start', prompt: 'p' }, status('running'), { type: 'stopped' }])
  assert.equal(agentStatus(state, 'coding_agent'), 'stopped')
})

test('appends reports within a turn and replaces them on the next', () => {
  const one = apply([{ type: 'start', prompt: 'p' }, report('a'), report('b')])
  assert.equal(one.outputs.coding_agent.text, 'a\n\nb')
  const two = apply([{ type: 'start', prompt: 'q' }], one)
  assert.equal(two.outputs.coding_agent.text, 'a\n\nb')
  assert.equal(apply([report('c')], two).outputs.coding_agent.text, 'c')
})

test('sends the API key header only when a key is given', async (t) => {
  const sent = []
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    sent.push(options.headers)
    return new Response('')
  })
  await runTask({ prompt: 'p', apiKey: 'sk-ant-test', onMessage() {} })
  await runTask({ prompt: 'p', apiKey: '', onMessage() {} })
  assert.equal(sent[0]['X-Anthropic-Api-Key'], 'sk-ant-test')
  assert.ok(!('X-Anthropic-Api-Key' in sent[1]))
})
