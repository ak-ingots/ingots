A check of the permissions that fails, the checker's service gone, skips its
operation alone in `run_each_in_group()`, logged at `WARNING` with its
traceback: it stopped the whole group, all the subscribers of an event.
