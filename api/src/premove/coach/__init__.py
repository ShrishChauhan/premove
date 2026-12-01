"""The coach gateway: explanations phrased by an LLM from engine facts.

The browser sends its engine output. The API builds the facts, the LLM phrases them, and the
claim check keeps only supported sentences. Every failure returns the template text.
"""
