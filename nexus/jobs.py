"""Runs one request in the background, so that a screen can show progress and ask for approval.

The agent waits when it wants to write a file. It continues when a person decides.
No answer in time counts as no. Only one request runs at a time, because the model
limits are shared and the call log belongs to one request.
"""
from threading import Event, Lock, Thread

TURN = Lock()
PATIENCE = 300      # seconds to wait for a person


class Job:
    """handle is nexus_agent.handle. It gets this job's own approve function."""

    def __init__(self, handle, request, library, index, patience=PATIENCE):
        self.request, self.patience = request, patience
        self.question = self.result = self.error = None
        self.state, self.answered, self.allowed = "waiting", Event(), False
        self.work = Thread(target=self.run, args=(handle, library, index), daemon=True)

    def start(self):
        self.work.start()
        return self

    def run(self, handle, library, index):
        with TURN:
            self.state = "working"
            try:
                self.result = handle(self.request, library, index, self.approve)
            except BaseException as error:      # SystemExit would otherwise end the thread silently
                self.error = f"{type(error).__name__}: {error}"
            self.question, self.state = None, "done"

    def approve(self, description, preview):
        self.allowed = False
        self.answered.clear()
        self.question = dict(description=description, preview=preview)
        self.answered.wait(self.patience)
        self.question = None
        return self.allowed is True

    def decide(self, allowed):
        """Called by the button. Does nothing if no question is open."""
        if self.question and not self.answered.is_set():
            self.allowed = allowed is True
            self.answered.set()
