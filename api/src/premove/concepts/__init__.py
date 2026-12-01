"""Concept cards: verified chess ideas a user collects by meeting them in a session.

The library lives in the `concepts` table, seeded by migration. `concepts_for` decides which
cards an item shows, from our detector and the item's tags. No LLM writes card text.
"""
