"""Background threading for LLM calls — prevents UI freeze."""

import threading


def run_in_thread(target, args=(), kwargs=None, on_done=None, on_error=None, root=None):
    """Run target(*args, **kwargs) in a daemon thread.

    on_done(result) and on_error(exception) are scheduled via root.after()
    so they execute on the main thread — safe for Tkinter widget access.
    """
    if kwargs is None:
        kwargs = {}

    def wrapper():
        try:
            result = target(*args, **kwargs)
            if on_done is not None and root is not None:
                root.after(0, lambda r=result: on_done(r))
        except Exception as e:
            if on_error is not None and root is not None:
                root.after(0, lambda exc=e: on_error(exc))

    t = threading.Thread(target=wrapper, daemon=True)
    t.start()
