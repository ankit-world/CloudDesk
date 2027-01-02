"""All SQL lives here. Repositories never commit: the caller's `session_scope()` does.

To update a record, load it and assign to its attributes inside the same `session_scope()`.
"""
