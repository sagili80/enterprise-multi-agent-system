export const AGENTS = [
  { id: 'coding_agent', label: 'Coding agent', panel: 'Code' },
  { id: 'reviewer_agent', label: 'Reviewer agent', panel: 'Review' },
  { id: 'testing_agent', label: 'Testing agent', panel: 'Tests' },
]

export const initialState = {
  sessionId: null,
  turn: 0,
  running: false,
  error: null,
  threads: {}, // thread_id -> { agent, status }, for the current turn
  delegated: {}, // agent -> true once the lead has sent it work this turn
  outputs: {}, // agent (or "lead") -> { text, turn }
  log: [],
}

// Keep the latest answer per panel: append within a turn, replace on a new one.
function addOutput(state, key, text) {
  const previous = state.outputs[key]
  const joined = previous?.turn === state.turn ? `${previous.text}\n\n${text}` : text
  return { ...state.outputs, [key]: { text: joined, turn: state.turn } }
}

function addLog(state, line) {
  return [...state.log, line]
}

export function reducer(state, action) {
  switch (action.type) {
    case 'start':
      return {
        ...state,
        turn: state.turn + 1,
        running: true,
        error: null,
        threads: {},
        delegated: {},
        log: addLog(state, `You: ${action.prompt}`),
      }
    case 'reset':
      return initialState
    case 'session':
      return { ...state, sessionId: action.session_id }
    case 'status':
      return { ...state, log: addLog(state, action.message) }
    case 'delegation':
      return {
        ...state,
        delegated: { ...state.delegated, [action.agent]: true },
        log: addLog(state, `Lead → ${action.agent}`),
      }
    case 'agent_status': {
      // A finished thread that is later archived stays "done".
      if (action.status === 'stopped' && state.threads[action.thread_id]?.status === 'done') {
        return state
      }
      return {
        ...state,
        threads: {
          ...state.threads,
          [action.thread_id]: { agent: action.agent, status: action.status },
        },
        log: addLog(state, `${action.agent}: ${action.status}`),
      }
    }
    case 'report':
      return {
        ...state,
        outputs: addOutput(state, action.agent, action.text),
        log: addLog(state, `${action.agent} → Lead: report received`),
      }
    case 'lead_message':
      return { ...state, outputs: addOutput(state, 'lead', action.text) }
    case 'tool':
      return { ...state, log: addLog(state, `Tool: ${action.name}`) }
    case 'warning':
      return { ...state, log: addLog(state, `Warning: ${action.message}`) }
    case 'error':
      return { ...state, running: false, error: action.message }
    case 'done':
      return { ...state, running: false, log: addLog(state, 'Done') }
    case 'stopped':
      return { ...state, running: false, log: addLog(state, 'Stopped by you') }
    default:
      return state
  }
}

/** One status per specialist, combining every thread it has in this turn. */
export function agentStatus(state, agent) {
  const statuses = Object.values(state.threads)
    .filter((thread) => thread.agent === agent)
    .map((thread) => thread.status)
  const found = ['running', 'blocked', 'delegated', 'done', 'stopped'].find((s) =>
    statuses.includes(s),
  )
  const status = found ?? (state.delegated[agent] ? 'delegated' : 'idle')
  // Once the run is over, nothing is still working.
  if (!state.running && (status === 'running' || status === 'delegated')) return 'stopped'
  return status
}
