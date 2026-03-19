# Buddy AI Assistant (Persistent Memory)

Buddy is a conversational AI assistant that **remembers information across chats** using a dedicated Memory API. Instead of relying only on the current conversation, Buddy stores important facts (preferences, personal info you choose to share, notes, etc.) as searchable “memories” and retrieves the most relevant ones later to keep responses consistent and personalized.

## How the system works

- **Memory API (FastAPI)**: The backend exposes endpoints to create, search, update, and delete memories.
- **Vector storage (PostgreSQL + `pgvector`)**: Each memory is embedded into a vector (meaning representation) and stored in Postgres. Search is done using similarity matching so it finds related memories even if wording changes.
- **Embedding providers**: The system can generate embeddings using **OpenAI** (default) or a **local SentenceTransformer** model.
- **Multi-tenant “storages”**: Requests include `X-Storage-Name` and `X-Storage-Key` headers so each user/workspace has an isolated memory space.
- **Buddy chat flow**:
  1. When you send a message, Buddy first **searches** for relevant memories.
  2. Those memories are provided as context to the chat model (e.g. `gpt-4o`).
  3. Buddy replies using the recalled context.
  4. When you share something worth keeping, the system saves it as a memory; when you ask to **forget/delete**, the system removes the matching memories.

## Why this gives “persistent memory”

Because memories are stored in the database (not just in the chat window), Buddy can **recall them in future sessions** by semantic search, enabling long-term personalization and continuity.
