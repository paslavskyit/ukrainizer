"""Compatibility for scripts importing the original agent module."""
import sys
from agents import claude

sys.modules[__name__] = claude
