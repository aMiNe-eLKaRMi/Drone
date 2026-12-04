"""Route searches in a dedicated process (ISS-45).

The return search used to run in a thread of the path_follower process. That
thread shares the Python GIL with every ROS callback (pose, depth heartbeat,
OctoMap install, control timer). Flight logs show the same A* expanding
~600 nodes/s in flight versus ~3,400 nodes/s offline, so a return that needs
~16k nodes took 26-28 s and a larger one passed the 45 s planning deadline.

The search itself is unchanged: the worker runs the same functions on a
pickled copy of the same immutable planning snapshot and returns the route
plus the diagnostics the guard used to read from the snapshot. If the worker
process cannot be started or dies, the executor falls back to the previous
in-process thread, so a planning failure still ends in the guard's existing
fail-closed path (hold, then safe landing), never in an unchecked route.
"""
import concurrent.futures
import multiprocessing
import os

DIAGNOSTIC_ATTRIBUTES = ('last_search', 'last_search_info', 'last_return_plan',
                         'last_replan_attempts', 'subsumed_dynamic')


def _function(kind):
    from . import trajectory, recovery
    return {'return_route': trajectory.return_route,
            'replan': trajectory.replan,
            'recovery_route': recovery.recovery_route}[kind]


def diagnostics(obstacles):
    result = {name: getattr(obstacles, name) for name in DIAGNOSTIC_ATTRIBUTES
              if hasattr(obstacles, name)}
    result['planned_dynamic'] = len(getattr(obstacles, 'dynamic', ()))
    return result


def apply_diagnostics(obstacles, values):
    for name, value in (values or {}).items():
        try:
            setattr(obstacles, name, value)
        except AttributeError:
            pass


def run(kind, args):
    """Worker entry point: (route points, snapshot diagnostics)."""
    points = _function(kind)(*args)
    obstacles = args[3]
    return (list(points) if points else points), diagnostics(obstacles)


def _warm_up():
    from . import trajectory, recovery  # noqa: F401  import numpy/scipy once
    import numpy  # noqa: F401
    return os.getpid()


class _Result:
    """Future adapter: result() returns the points and installs diagnostics."""

    def __init__(self, future, snapshot):
        self._future, self._snapshot = future, snapshot

    def done(self):
        return self._future.done()

    def cancel(self):
        return self._future.cancel()

    def result(self, timeout=None):
        points, values = self._future.result(timeout)
        apply_diagnostics(self._snapshot, values)
        return points


class PlanningExecutor:
    """One search at a time, out of process when possible."""

    def __init__(self, logger=None, use_process=True):
        self.logger = logger
        self.mode = 'thread'
        self._thread = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        self._process = None
        if use_process and os.environ.get('UAS_PLANNER_IN_PROCESS', '1') != '0':
            try:
                context = multiprocessing.get_context('spawn')
                self._process = concurrent.futures.ProcessPoolExecutor(max_workers=1, mp_context=context)
                self._warm = self._process.submit(_warm_up)
                self.mode = 'process'
            except Exception as exc:  # pragma: no cover - platform dependent
                self._log(f'[PLANNER_WORKER] process unavailable ({type(exc).__name__}: {exc}); using thread')
                self._process = None

    def _log(self, text):
        if self.logger is not None:
            self.logger.warning(text)

    def submit_search(self, kind, *args):
        """Run trajectory/recovery search ``kind`` on ``args`` (snapshot at index 3)."""
        if self._process is not None:
            try:
                return _Result(self._process.submit(run, kind, args), args[3])
            except Exception as exc:
                self._log(f'[PLANNER_WORKER] process submit failed ({type(exc).__name__}: {exc}); '
                          'falling back to the in-process thread')
                self._process = None
                self.mode = 'thread'
        return _Result(self._thread.submit(run, kind, args), args[3])

    def submit(self, function, *args):
        """Plain callable (cached routes); always in-process."""
        return self._thread.submit(function, *args)

    def shutdown(self, wait=False, cancel_futures=True):
        self._thread.shutdown(wait=wait, cancel_futures=cancel_futures)
        if self._process is not None:
            self._process.shutdown(wait=wait, cancel_futures=cancel_futures)
