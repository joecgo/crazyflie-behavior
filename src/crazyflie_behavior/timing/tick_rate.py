"""The tick rate, shared by the tick loop and the landing at disconnect, whose passes stand in for ticks (ADR-0023,
ADR-0105)."""

TICK_RATE = 20.0
"""Ticks per second (ADR-0023).

Before raising it: the firmware stops the motors and restarts, in flight too, if a packet arrives while its queue of 5
incoming radio packets is full (`docs/verified-facts.md`).
"""
