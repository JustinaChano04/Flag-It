"""Developer trace: a live view of one transaction moving through the pipeline. Off unless FLAG_IT_DEV_TOOLS=1.

Stage results come from Postgres (they are kept forever). Job and agent events, which Postgres does not hold,
go to a Redis stream per transaction that expires 24 hours after its last event. See events.py and trace.py.
"""
