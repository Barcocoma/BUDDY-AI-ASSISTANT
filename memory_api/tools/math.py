"""
Math tool for performing calculations.
"""

from __future__ import annotations

import math
from typing import Any, Dict

from .base import Tool, ToolResult


class MathTool(Tool):
    """Tool for performing mathematical calculations."""

    @property
    def name(self) -> str:
        return "calculate"

    @property
    def description(self) -> str:
        return "Performs mathematical calculations. Can handle basic arithmetic, trigonometry, logarithms, and more."

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "Mathematical expression to evaluate (e.g., '2 + 2', 'sqrt(16)', 'sin(pi/2)')",
                }
            },
            "required": ["expression"],
        }

    async def execute(self, **kwargs: Any) -> ToolResult:
        """Execute the calculation."""
        expression = kwargs.get("expression", "").strip()

        if not expression:
            return ToolResult(
                success=False,
                error="Expression is required",
            )

        try:
            # Safe evaluation with limited functions
            allowed_names = {
                k: v
                for k, v in math.__dict__.items()
                if not k.startswith("__")
            }
            allowed_names.update({
                "abs": abs,
                "round": round,
                "min": min,
                "max": max,
                "sum": sum,
            })

            # Replace common constants
            expression = expression.replace("pi", str(math.pi))
            expression = expression.replace("e", str(math.e))

            result = eval(expression, {"__builtins__": {}}, allowed_names)
            return ToolResult(
                success=True,
                result=result,
                metadata={"expression": expression},
            )
        except Exception as e:
            return ToolResult(
                success=False,
                error=f"Calculation error: {str(e)}",
            )

