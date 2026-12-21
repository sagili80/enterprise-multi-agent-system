import { useReducer, useRef, useState } from 'react'
import { runTask } from './api.js'
import { AGENTS, agentStatus, initialState, reducer } from './state.js'

const STATUS_STYLES = {
  idle: 'bg-slate-600',
  delegated: 'bg-amber-400',
  running: 'bg-sky-400 animate-pulse',
  done: 'bg-emerald-400',
  blocked: 'bg-rose-400',
  stopped: 'bg-slate-400',
}

function AgentCard({ label, status }) {
  return (
    <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-900 px-4 py-3">
      <span className="font-medium">{label}</span>
      <span className="flex items-center gap-2 text-sm text-slate-400">
        <span className={`h-2.5 w-2.5 rounded-full ${STATUS_STYLES[status]}`} />
        {status}
      </span>
    </div>
  )
}

function Panel({ title, output, turn, className = '' }) {
  return (
    <section
      className={`flex min-w-0 flex-col rounded-lg border border-slate-800 bg-slate-900 ${className}`}
    >
      <h2 className="flex items-baseline justify-between border-b border-slate-800 px-4 py-2 text-sm font-semibold">
        {title}
        {output && output.turn !== turn && (
          <span className="font-normal text-slate-500">from an earlier task</span>
        )}
      </h2>
      <pre className="h-80 overflow-auto p-4 font-mono text-sm break-words whitespace-pre-wrap text-slate-300">
        {output?.text ?? <span className="text-slate-600">No output yet.</span>}
      </pre>
    </section>
  )
}

export default function App() {
  const [state, dispatch] = useReducer(reducer, initialState)
  const [prompt, setPrompt] = useState('')
  const [apiKey, setApiKey] = useState('') // kept in memory only, never stored
  const abort = useRef(null)
  const sessionKey = useRef('') // the key that created the current session

  async function submit(event) {
    event.preventDefault()
    const task = prompt.trim()
    if (!task || state.running) return

    // A session only works with the key that created it.
    const key = apiKey.trim()
    let { sessionId } = state
    if (sessionId && key !== sessionKey.current) {
      dispatch({ type: 'reset' })
      sessionId = null
    }
    sessionKey.current = key

    const controller = new AbortController()
    abort.current = controller
    dispatch({ type: 'start', prompt: task })
    setPrompt('')

    let ended = false
    try {
      await runTask({
        prompt: task,
        sessionId,
        apiKey: key,
        signal: controller.signal,
        onMessage: (message) => {
          if (message.type === 'done' || message.type === 'error') ended = true
          dispatch(message)
        },
      })
      if (!ended) dispatch({ type: 'error', message: 'The connection closed early.' })
    } catch (error) {
      dispatch(
        controller.signal.aborted
          ? { type: 'stopped' }
          : { type: 'error', message: `Request failed: ${error.message}` },
      )
    }
  }

  return (
    <main className="mx-auto max-w-7xl space-y-6 p-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">SDLC Multi-Agent Console</h1>
          <p className="text-sm text-slate-400">
            {state.sessionId ? `Session ${state.sessionId}` : 'No session yet'}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <input
            type="password"
            value={apiKey}
            onChange={(event) => setApiKey(event.target.value)}
            disabled={state.running}
            autoComplete="off"
            spellCheck={false}
            aria-label="Anthropic API key"
            placeholder="Anthropic API key"
            className="w-64 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm focus:border-sky-500 focus:outline-none disabled:opacity-40"
          />
          <button
            type="button"
            onClick={() => dispatch({ type: 'reset' })}
            disabled={state.running}
            className="rounded-lg border border-slate-700 px-4 py-2 text-sm hover:bg-slate-800 disabled:opacity-40"
          >
            New session
          </button>
        </div>
      </header>

      <form onSubmit={submit} className="space-y-3">
        <textarea
          value={prompt}
          onChange={(event) => setPrompt(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) submit(event)
          }}
          rows={3}
          maxLength={20000}
          aria-label="SDLC task"
          placeholder="Describe a task, e.g. Write a Python function that validates an email address, then review and test it."
          className="w-full rounded-lg border border-slate-700 bg-slate-900 p-3 focus:border-sky-500 focus:outline-none"
        />
        <div className="flex gap-3">
          <button
            type="submit"
            disabled={state.running || !prompt.trim()}
            className="rounded-lg bg-sky-600 px-5 py-2 font-medium hover:bg-sky-500 disabled:opacity-40"
          >
            {state.running ? 'Running…' : 'Run task'}
          </button>
          {state.running && (
            <button
              type="button"
              onClick={() => abort.current?.abort()}
              className="rounded-lg border border-rose-700 px-5 py-2 text-rose-300 hover:bg-rose-950"
            >
              Stop
            </button>
          )}
        </div>
      </form>

      {state.error && (
        <p role="alert" className="rounded-lg border border-rose-800 bg-rose-950 px-4 py-3 text-rose-200">
          {state.error}
        </p>
      )}

      <div aria-live="polite" className="grid gap-3 sm:grid-cols-3">
        {AGENTS.map((agent) => (
          <AgentCard key={agent.id} label={agent.label} status={agentStatus(state, agent.id)} />
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        {AGENTS.map((agent) => (
          <Panel
            key={agent.id}
            title={agent.panel}
            output={state.outputs[agent.id]}
            turn={state.turn}
          />
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Panel title="SDLC Lead" output={state.outputs.lead} turn={state.turn} className="lg:col-span-2" />
        <section className="rounded-lg border border-slate-800 bg-slate-900">
          <h2 className="border-b border-slate-800 px-4 py-2 text-sm font-semibold">Activity</h2>
          <ol className="h-80 space-y-1 overflow-auto p-4 text-sm text-slate-400">
            {state.log.map((line, index) => (
              <li key={index} className="break-words">
                {line}
              </li>
            ))}
          </ol>
        </section>
      </div>
    </main>
  )
}
