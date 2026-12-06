"""System 1 decision engine.

Deterministic, typed decision models (Boolean, Choice, Score, Classification).
They receive structured inputs (policy conditions extracted from the
organization's documents + facts extracted from the user's question) and never
call an LLM. Same inputs -> same outputs, which makes them testable and auditable.

This is a custom Python implementation in the spirit of "System 1" models; it is
not an external framework such as Laya or TypeSafe Jev.
"""
