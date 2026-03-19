"""
Buddy AI Assistant - A conversational AI that can remember and recall information.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional
from uuid import UUID

from openai import AsyncOpenAI

from .service import MemoryService
from .tools import ToolRegistry, get_tool_registry


class BuddyAI:
    """
    AI assistant that can chat and remember information using the Memory API.
    """

    def __init__(
        self,
        *,
        memory_service: MemoryService,
        openai_api_key: str,
        chat_model: str = "gpt-4o",
        storage_id: str,
        storage_name: str,
        tool_registry: Optional[ToolRegistry] = None,
    ):
        self.memory_service = memory_service
        self.client = AsyncOpenAI(api_key=openai_api_key)
        self.chat_model = chat_model
        self.storage_id = storage_id
        self.storage_name = storage_name
        self.tool_registry = tool_registry or get_tool_registry()

    async def chat(
        self,
        *,
        message: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        """
        Process a chat message:
        1. Search relevant memories
        2. Use LLM to determine if we should save information
        3. Generate response
        4. Save information if needed
        """
        conversation_history = conversation_history or []

        # Step 1: Search for relevant memories
        relevant_memories = await self.memory_service.search_memories(
            storage_id=self.storage_id,
            query=message,
            top_k=5,
        )

        # Format memories for context
        memory_context = ""
        if relevant_memories:
            memory_context = "\n\nRelevant memories:\n"
            for mem in relevant_memories:
                memory_context += f"- {mem['content']}\n"

        # Step 2: Use LLM to determine if we should save information and generate response
        system_prompt = f"""You are Buddy, a helpful and friendly AI assistant. You can remember information about the user and recall it later.

Your capabilities:
1. Answer questions naturally and conversationally
2. Remember facts about the user (birthday, preferences, personal info, etc.)
3. Recall saved information when asked
4. DELETE memories when the user asks you to forget or delete something
5. Use tools to help the user (calculations, calendar, search, etc.)

When the user tells you something about themselves (like their birthday, preferences, personal information, etc.), you should acknowledge it and indicate that you'll remember it. The system will automatically save it to your memory.

When the user asks you to DELETE, FORGET, or REMOVE something from memory (e.g., "delete my birthday", "forget my favorite color", "remove that from memory"), you should acknowledge that you will delete it. The system will automatically delete those memories.

When answering questions, use the relevant memories provided to you. If you don't have information in memory, you can use tools to help find answers.

Use tools when appropriate:
- Use 'calculate' for math problems
- Use 'calendar' for date-related questions or to manage events
- Use 'search' when you need current information not in memory

Be friendly, conversational, and helpful. Keep responses concise but warm."""

        messages = [
            {"role": "system", "content": system_prompt},
        ]

        # Add memory context if available
        if memory_context:
            messages.append(
                {
                    "role": "system",
                    "content": f"Context from your memory:{memory_context}",
                }
            )

        # Add conversation history
        messages.extend(conversation_history)

        # Add current message
        messages.append({"role": "user", "content": message})

        # Step 3: Generate response with tool support
        tools = self.tool_registry.get_openai_functions()
        
        response = await self.client.chat.completions.create(
            model=self.chat_model,
            messages=messages,
            tools=tools if tools else None,
            tool_choice="auto",
            temperature=0.7,
            max_tokens=500,
        )

        assistant_message_obj = response.choices[0].message
        assistant_message = assistant_message_obj.content or ""
        
        # Handle tool calls if any
        tool_calls_made = []
        if assistant_message_obj.tool_calls:
            # Add assistant message with tool calls to conversation
            messages.append(assistant_message_obj)
            
            # Execute each tool call
            for tool_call in assistant_message_obj.tool_calls:
                tool_name = tool_call.function.name
                tool_args = json.loads(tool_call.function.arguments)
                
                # Get and execute the tool
                tool = self.tool_registry.get(tool_name)
                if tool:
                    tool_result = await tool.execute(**tool_args)
                    tool_calls_made.append({
                        "tool": tool_name,
                        "result": tool_result.to_dict(),
                    })
                    
                    # Add tool result to messages
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": json.dumps(tool_result.to_dict()),
                    })
                else:
                    # Tool not found
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": json.dumps({
                            "success": False,
                            "error": f"Tool '{tool_name}' not found",
                        }),
                    })
            
            # Get final response after tool execution
            final_response = await self.client.chat.completions.create(
                model=self.chat_model,
                messages=messages,
                tools=tools if tools else None,
                tool_choice="auto",
                temperature=0.7,
                max_tokens=500,
            )
            assistant_message = final_response.choices[0].message.content or ""

        # Step 4: Check if user wants to delete memories
        delete_decision = await self._should_delete_memory(message, assistant_message, relevant_memories)
        deleted_memories_count = 0
        
        if delete_decision.get("should_delete", False):
            # Strategy 1: If user says "delete that" or similar, delete the most relevant memories
            if delete_decision.get("delete_relevant", False) and relevant_memories:
                # Delete the top relevant memories directly by ID
                for mem in relevant_memories[:3]:  # Delete top 3 most relevant
                    try:
                        # Handle both string and UUID formats
                        memory_id = mem['id']
                        if isinstance(memory_id, str):
                            memory_id = UUID(memory_id)
                        elif not isinstance(memory_id, UUID):
                            continue
                        
                        deleted = await self.memory_service.delete_memory(
                            storage_id=self.storage_id,
                            memory_id=memory_id
                        )
                        if deleted:
                            deleted_memories_count += 1
                    except Exception as e:
                        # Log error but continue with other deletions
                        print(f"Error deleting memory {mem.get('id')}: {e}")
                        pass
            
            # Strategy 2: Delete by keywords (for specific requests like "delete my birthday")
            delete_keywords = delete_decision.get("delete_keywords", [])
            if delete_keywords:
                for keyword in delete_keywords:
                    deleted_count = self.memory_service.database.delete_memories_by_content_search(
                        storage_id=self.storage_id,
                        search_term=keyword
                    )
                    deleted_memories_count += deleted_count
            
            # Strategy 3: If we have specific memory IDs to delete
            memory_ids_to_delete = delete_decision.get("memory_ids", [])
            if memory_ids_to_delete:
                for memory_id_str in memory_ids_to_delete:
                    try:
                        memory_id = UUID(memory_id_str) if isinstance(memory_id_str, str) else memory_id_str
                        deleted = await self.memory_service.delete_memory(
                            storage_id=self.storage_id,
                            memory_id=memory_id
                        )
                        if deleted:
                            deleted_memories_count += 1
                    except Exception as e:
                        print(f"Error deleting memory {memory_id_str}: {e}")
                        pass

        # Step 5: Determine if we should save information
        # Use LLM to extract facts that should be saved
        save_decision = await self._should_save_information(message, assistant_message)

        saved_memory = None
        if save_decision["should_save"]:
            # Check if this is an edit/update request
            is_edit_request = await self._is_edit_request(message, assistant_message, relevant_memories)
            
            if is_edit_request.get("is_edit", False):
                # This is an edit request - delete old memories first
                # Strategy 1: Delete relevant memories if user says "edit that"
                if is_edit_request.get("edit_relevant", False) and relevant_memories:
                    # Delete the top relevant memories directly by ID
                    for mem in relevant_memories[:3]:  # Delete top 3 most relevant
                        try:
                            # Handle both string and UUID formats
                            memory_id = mem['id']
                            if isinstance(memory_id, str):
                                memory_id = UUID(memory_id)
                            elif not isinstance(memory_id, UUID):
                                continue
                            
                            await self.memory_service.delete_memory(
                                storage_id=self.storage_id,
                                memory_id=memory_id
                            )
                        except Exception as e:
                            print(f"Error deleting memory during edit {mem.get('id')}: {e}")
                            pass
                
                # Strategy 2: Delete by keywords
                old_memory_keywords = is_edit_request.get("old_memory_keywords", [])
                if old_memory_keywords:
                    # Delete memories that match the old information
                    for keyword in old_memory_keywords:
                        self.memory_service.database.delete_memories_by_content_search(
                            storage_id=self.storage_id,
                            search_term=keyword
                        )
            
            # Save the new/updated information
            memory_content = save_decision.get("memory_content") or message
            saved_memory = await self.memory_service.add_memory(
                storage_id=self.storage_id,
                storage_name=self.storage_name,
                content=memory_content,
                metadata={
                    "type": "user_fact",
                    "source_message": message,
                    "extracted_by": "buddy_ai",
                    "is_edit": is_edit_request.get("is_edit", False),
                },
            )

        return {
            "response": assistant_message,
            "saved_memory": saved_memory,
            "relevant_memories_used": len(relevant_memories),
            "tools_used": tool_calls_made,
            "deleted_memories_count": deleted_memories_count,
        }

    async def _should_save_information(
        self, user_message: str, assistant_response: str
    ) -> Dict[str, Any]:
        """
        Use LLM to determine if the user provided information worth saving.
        Returns dict with 'should_save' boolean and optional 'memory_content'.
        """
        prompt = f"""Analyze this conversation and determine if the user provided factual information about themselves that should be remembered.

User message: "{user_message}"
Assistant response: "{assistant_response}"

Examples of information to save:
- Personal facts about the user (birthday, preferences, job, location, etc.)
- User's likes, dislikes, or interests
- Important personal information shared by the user

Examples NOT to save:
- Questions asked by the user
- Requests or commands
- General conversation that doesn't contain personal facts

Respond with JSON only:
{{
    "should_save": true/false,
    "memory_content": "concise fact to remember" (only if should_save is true)
}}

If should_save is false, omit memory_content."""

        try:
            response = await self.client.chat.completions.create(
                model=self.chat_model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a fact extraction system. Respond only with valid JSON.",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,
                max_tokens=200,
            )

            result_text = response.choices[0].message.content.strip()
            # Remove markdown code blocks if present
            if result_text.startswith("```"):
                result_text = result_text.split("```")[1]
                if result_text.startswith("json"):
                    result_text = result_text[4:]
                result_text = result_text.strip()

            decision = json.loads(result_text)
            return decision
        except Exception:
            # If extraction fails, use simple heuristics
            # Check if message contains personal information patterns
            personal_keywords = [
                "my birthday",
                "my name is",
                "i like",
                "i love",
                "i work",
                "i live",
                "my favorite",
                "i am",
                "i'm",
                "i prefer",
                "i have",
            ]
            message_lower = user_message.lower()
            should_save = any(keyword in message_lower for keyword in personal_keywords)

            return {
                "should_save": should_save,
                "memory_content": user_message if should_save else None,
            }

    async def _is_edit_request(
        self, user_message: str, assistant_response: str, relevant_memories: List[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Detect if the user is trying to edit/update an existing memory.
        Returns dict with 'is_edit' boolean and 'old_memory_keywords' list.
        """
        if relevant_memories is None:
            relevant_memories = []
            
        # Build context about relevant memories
        relevant_memories_context = ""
        if relevant_memories:
            relevant_memories_context = "\n\nRelevant memories that might be edited:\n"
            for i, mem in enumerate(relevant_memories[:5]):
                relevant_memories_context += f"{i+1}. ID: {mem['id']}, Content: {mem['content']}\n"
        
        prompt = f"""Analyze this conversation to determine if the user is trying to EDIT or UPDATE existing information.

User message: "{user_message}"
Assistant response: "{assistant_response}"
{relevant_memories_context}

Examples of EDIT requests:
- "Change my birthday to January 1, 2027" (editing birthday)
- "Update my favorite color to red" (editing favorite color)
- "My birthday is actually March 20, not September" (correcting birthday)
- "Edit my name to John" (editing name)
- "Change that to red" (editing the most relevant memory)

Examples that are NOT edits (just new information):
- "My birthday is September 15, 2026" (first time sharing, no correction mentioned)
- "I like pizza" (new information)

If the user says "change that" or "edit that" and there are relevant memories above, set edit_relevant to true.
Extract keywords for what's being edited (e.g., "birthday", "favorite color", "name").

Respond with JSON only:
{{
    "is_edit": true/false,
    "edit_relevant": true/false (true if user says "change that" or similar, and there are relevant memories),
    "old_memory_keywords": ["keyword1", "keyword2"] (keywords extracted from user message, e.g. ["birthday"], ["favorite", "color"])
}}

If is_edit is false, omit all other fields."""

        try:
            response = await self.client.chat.completions.create(
                model=self.chat_model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a fact extraction system. Respond only with valid JSON.",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,
                max_tokens=200,
            )

            result_text = response.choices[0].message.content.strip()
            # Remove markdown code blocks if present
            if result_text.startswith("```"):
                result_text = result_text.split("```")[1]
                if result_text.startswith("json"):
                    result_text = result_text[4:]
                result_text = result_text.strip()

            decision = json.loads(result_text)
            return decision
        except Exception:
            # If extraction fails, use simple heuristics
            message_lower = user_message.lower()
            edit_keywords = ["change", "update", "edit", "correct", "actually", "not", "instead", "baguhin", "palitan"]
            is_edit = any(keyword in message_lower for keyword in edit_keywords)
            
            # Check if user wants to edit "that" or the most relevant memory
            edit_relevant = False
            if is_edit and ("that" in message_lower or "yan" in message_lower or "yon" in message_lower):
                edit_relevant = len(relevant_memories) > 0
            
            # Extract keywords from the message for finding old memories
            old_keywords = []
            if is_edit and not edit_relevant:
                # Extract all meaningful words from the message
                import re
                words = re.findall(r'\b\w+\b', message_lower)
                skip_words = {"change", "update", "edit", "correct", "to", "my", "the", "that", "actually", "not", "instead", "baguhin", "palitan", "yan", "yon", "mo", "ko", "ang", "sa"}
                
                # Add meaningful words as keywords
                for word in words:
                    if word not in skip_words and len(word) > 2:
                        old_keywords.append(word)
                
                # Also check for common patterns
                if "favorite" in message_lower or "favourite" in message_lower or "paborito" in message_lower:
                    old_keywords.append("favorite")
                if "color" in message_lower or "colour" in message_lower or "kulay" in message_lower:
                    old_keywords.append("color")
            
            return {
                "is_edit": is_edit,
                "edit_relevant": edit_relevant,
                "old_memory_keywords": old_keywords if is_edit else [],
            }

    async def _should_delete_memory(
        self, user_message: str, assistant_response: str, relevant_memories: List[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Detect if the user wants to delete/forget a memory.
        Returns dict with 'should_delete' boolean and 'delete_keywords' list.
        """
        if relevant_memories is None:
            relevant_memories = []
            
        # Build context about relevant memories
        relevant_memories_context = ""
        if relevant_memories:
            relevant_memories_context = "\n\nRelevant memories that might be deleted:\n"
            for i, mem in enumerate(relevant_memories[:5]):
                relevant_memories_context += f"{i+1}. ID: {mem['id']}, Content: {mem['content']}\n"
        
        prompt = f"""Analyze this conversation to determine if the user wants to DELETE, FORGET, or REMOVE information from memory.

User message: "{user_message}"
Assistant response: "{assistant_response}"
{relevant_memories_context}

Examples of DELETE requests:
- "Delete my birthday from memory" → delete memories about birthday
- "Forget my favorite color" → delete memories about favorite color
- "Remove my birthday" → delete memories about birthday
- "Delete that memory" → delete the most relevant memory shown above
- "Forget what I told you about my birthday" → delete memories about birthday
- "I don't want you to remember my birthday anymore" → delete memories about birthday
- "Delete that" → delete the most relevant memory

Examples that are NOT delete requests:
- "What is my birthday?" (just asking)
- "Tell me about my birthday" (just asking)
- "My birthday is September 15" (saving new info)

If the user says "delete that" or "forget that" and there are relevant memories above, set delete_relevant to true.
If the user mentions a specific topic (like "birthday", "favorite color", "name"), extract keywords for that topic.

Respond with JSON only:
{{
    "should_delete": true/false,
    "delete_relevant": true/false (true if user says "delete that" or similar, and there are relevant memories),
    "delete_keywords": ["keyword1", "keyword2"] (keywords extracted from user message, e.g. ["birthday"], ["favorite", "color"]),
    "memory_ids": ["id1", "id2"] (optional: specific memory IDs to delete if mentioned)
}}

If should_delete is false, omit all other fields."""

        try:
            response = await self.client.chat.completions.create(
                model=self.chat_model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a fact extraction system. Respond only with valid JSON.",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,
                max_tokens=200,
            )

            result_text = response.choices[0].message.content.strip()
            # Remove markdown code blocks if present
            if result_text.startswith("```"):
                result_text = result_text.split("```")[1]
                if result_text.startswith("json"):
                    result_text = result_text[4:]
                result_text = result_text.strip()

            decision = json.loads(result_text)
            return decision
        except Exception:
            # If extraction fails, use simple heuristics
            message_lower = user_message.lower()
            delete_keywords_list = ["delete", "forget", "remove", "erase", "clear", "tanggalin", "kalimutan"]
            should_delete = any(keyword in message_lower for keyword in delete_keywords_list)
            
            # Check if user wants to delete "that" or the most relevant memory
            delete_relevant = False
            if should_delete and ("that" in message_lower or "yan" in message_lower or "yon" in message_lower):
                delete_relevant = len(relevant_memories) > 0
            
            # Extract keywords from the message for finding memories to delete
            delete_keywords = []
            if should_delete and not delete_relevant:
                # Extract all meaningful words from the message (skip common words)
                import re
                words = re.findall(r'\b\w+\b', message_lower)
                skip_words = {"delete", "forget", "remove", "erase", "clear", "my", "the", "that", "from", "memory", "tanggalin", "kalimutan", "yan", "yon", "mo", "ko", "ang", "sa"}
                
                # Add meaningful words as keywords
                for word in words:
                    if word not in skip_words and len(word) > 2:
                        delete_keywords.append(word)
                
                # Also check for common patterns
                if "favorite" in message_lower or "favourite" in message_lower or "paborito" in message_lower:
                    delete_keywords.append("favorite")
                if "color" in message_lower or "colour" in message_lower or "kulay" in message_lower:
                    delete_keywords.append("color")
            
            return {
                "should_delete": should_delete,
                "delete_relevant": delete_relevant,
                "delete_keywords": delete_keywords if should_delete else [],
            }

