import { useEffect, useState, useRef } from 'react'

const API_URL = 'http://localhost:8000/buddy/chat'

function App() {
  const [storageName, setStorageName] = useState('my-buddy')
  const [storageKey, setStorageKey] = useState('')
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [showConfig, setShowConfig] = useState(false)
  const messagesEndRef = useRef(null)

  // Load storage credentials from localStorage
  useEffect(() => {
    const savedName = localStorage.getItem('buddy_storage_name')
    const savedKey = localStorage.getItem('buddy_storage_key')
    if (savedName) setStorageName(savedName)
    if (savedKey) {
      setStorageKey(savedKey)
    } else {
      setShowConfig(true)
    }
  }, [])

  useEffect(() => {
    if (messagesEndRef.current) {
      messagesEndRef.current.scrollIntoView({ behavior: 'smooth' })
    }
  }, [messages])

  const handleSaveConfig = (e) => {
    e.preventDefault()
    if (!storageKey.trim()) return
    localStorage.setItem('buddy_storage_name', storageName.trim() || 'my-buddy')
    localStorage.setItem('buddy_storage_key', storageKey.trim())
    setShowConfig(false)
  }

  const handleSend = async () => {
    if (!input.trim() || !storageKey.trim() || isLoading) return

    const userMessage = {
      id: crypto.randomUUID(),
      role: 'user',
      content: input.trim(),
      timestamp: new Date().toISOString(),
    }

    const history = [...messages, userMessage].map((m) => ({
      role: m.role,
      content: m.content,
    }))

    setMessages((prev) => [...prev, userMessage])
    setInput('')
    setIsLoading(true)

    try {
      const resp = await fetch(API_URL, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-Storage-Name': storageName,
          'X-Storage-Key': storageKey,
        },
        body: JSON.stringify({
          message: userMessage.content,
          conversation_history: history,
        }),
      })

      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status}`)
      }

      const data = await resp.json()
      const assistantMessage = {
        id: crypto.randomUUID(),
        role: 'assistant',
        content: data.response,
        timestamp: new Date().toISOString(),
        savedMemory: data.saved_memory,
        toolsUsed: data.tools_used,
        relevantMemories: data.relevant_memories_used,
      }
      setMessages((prev) => [...prev, assistantMessage])
    } catch (err) {
      const errorMessage = {
        id: crypto.randomUUID(),
        role: 'assistant',
        content: `Error talking to Buddy: ${err.message}`,
        timestamp: new Date().toISOString(),
        isError: true,
      }
      setMessages((prev) => [...prev, errorMessage])
    } finally {
      setIsLoading(false)
    }
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  const handleNewChat = () => {
    setMessages([])
  }

  const handleClearStorage = () => {
    localStorage.removeItem('buddy_storage_name')
    localStorage.removeItem('buddy_storage_key')
    setStorageName('my-buddy')
    setStorageKey('')
    setMessages([])
    setShowConfig(true)
  }

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="sidebar-header">
          <button className="new-chat-btn" onClick={handleNewChat}>
            + New chat
          </button>
        </div>
        <div className="sidebar-body">
          <div className="sidebar-section-title">Buddy Sessions</div>
          {messages.length === 0 ? (
            <div className="sidebar-empty">No messages yet</div>
          ) : (
            <div className="sidebar-hint">
              Current session with Buddy is active. Use "New chat" to clear.
            </div>
          )}
        </div>
        <div className="sidebar-footer">
          <button className="settings-btn" onClick={() => setShowConfig(true)}>
            Storage settings
          </button>
          <button className="settings-btn secondary" onClick={handleClearStorage}>
            Clear storage
          </button>
        </div>
      </aside>

      <main className="chat">
        <header className="chat-header">
          <div>
            <div className="chat-title">Buddy</div>
            <div className="chat-subtitle">Personal AI with memory (Buddy backend)</div>
          </div>
          <div className="chat-storage">
            <span className="badge">Storage: {storageName || 'my-buddy'}</span>
          </div>
        </header>

        <section className="chat-messages">
          {messages.length === 0 && (
            <div className="chat-empty">
              <h1>Welcome to Buddy</h1>
              <p>Start a conversation and Buddy will remember important things you tell it.</p>
              <ul>
                <li>Tell Buddy your birthday or preferences</li>
                <li>Ask it to recall what you said earlier</li>
                <li>Use it as a smart assistant with memory</li>
              </ul>
            </div>
          )}

          {messages.map((m) => (
            <div
              key={m.id}
              className={`message ${m.role === 'user' ? 'user' : 'assistant'} ${
                m.isError ? 'error' : ''
              }`}
            >
              <div className="message-avatar">
                {m.role === 'user' ? (
                  <div className="avatar user-avatar">You</div>
                ) : (
                  <div className="avatar assistant-avatar">B</div>
                )}
              </div>
              <div className="message-body">
                <div className="message-content">{m.content}</div>
                {m.savedMemory && (
                  <div className="message-meta">
                    💾 Memory saved: {m.savedMemory.content}
                  </div>
                )}
                {m.toolsUsed && m.toolsUsed.length > 0 && (
                  <div className="message-meta">
                    🔧 Tools used: {m.toolsUsed.map((t) => t.tool).join(', ')}
                  </div>
                )}
                {m.relevantMemories > 0 && (
                  <div className="message-meta">
                    🧠 Used {m.relevantMemories} relevant memories
                  </div>
                )}
              </div>
            </div>
          ))}
          <div ref={messagesEndRef} />
        </section>

        <footer className="chat-input">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={
              storageKey
                ? 'Message Buddy... (Enter to send, Shift+Enter for new line)'
                : 'Set your storage key first in Storage settings'
            }
            disabled={!storageKey || isLoading}
          />
          <button onClick={handleSend} disabled={!input.trim() || !storageKey || isLoading}>
            {isLoading ? 'Sending...' : 'Send'}
          </button>
        </footer>

        {showConfig && (
          <div className="modal-backdrop">
            <div className="modal">
              <h2>Buddy Storage Settings</h2>
              <p>
                Enter the storage name and key you created with
                <code>register-storage.ps1</code>.
              </p>
              <form onSubmit={handleSaveConfig} className="modal-form">
                <label>
                  Storage name
                  <input
                    type="text"
                    value={storageName}
                    onChange={(e) => setStorageName(e.target.value)}
                    placeholder="my-buddy"
                  />
                </label>
                <label>
                  Storage key
                  <input
                    type="password"
                    value={storageKey}
                    onChange={(e) => setStorageKey(e.target.value)}
                    placeholder="Paste your storage key here"
                  />
                </label>
                <div className="modal-actions">
                  <button type="submit">Save</button>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => setShowConfig(false)}
                    disabled={!storageKey.trim()}
                  >
                    Close
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}
      </main>
    </div>
  )
}

export default App



