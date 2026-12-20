"""The tools Claude may call.

Claude never computes: every number, date and rule it may mention comes back from one of these.
"""

from .claims import claim_to_read_back
from .runner import ToolResult, run_tool
from .schemas import TOOLS

__all__ = ["TOOLS", "ToolResult", "claim_to_read_back", "run_tool"]
