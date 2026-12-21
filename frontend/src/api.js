const API_URL = (import.meta.env?.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '')

/** Split buffered SSE text into parsed messages and the unfinished remainder. */
export function parseSSE(buffer) {
  const frames = buffer.split('\n\n')
  const rest = frames.pop()
  const messages = frames
    .filter((frame) => frame.startsWith('data: '))
    .map((frame) => JSON.parse(frame.slice(6)))
  return { messages, rest }
}

/** POST a task to /run and call onMessage for every event the server streams. */
export async function runTask({ prompt, sessionId, apiKey, signal, onMessage }) {
  const response = await fetch(`${API_URL}/run`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(apiKey && { 'X-Anthropic-Api-Key': apiKey }),
    },
    body: JSON.stringify({ prompt, session_id: sessionId }),
    signal,
  })
  if (!response.ok) throw new Error(`Server returned ${response.status}`)

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) return
    const parsed = parseSSE(buffer + value)
    buffer = parsed.rest
    parsed.messages.forEach(onMessage)
  }
}
