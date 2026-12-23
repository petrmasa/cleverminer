import sys
import time
import multiprocessing
import progressbar


class _parallel_mixin:
    def _maybe_split_generic(self, ced_type, depth, candidates):
        """
        Gives part of the current task's work to other workers.

        Background: mining is a search. For each cedent (ante, succ, cond,
        ...) it chooses which attributes the cedent contains, one after
        another in a fixed order, and for each chosen attribute it tries the
        category combinations. Parallel mining cuts this search into *tasks*.
        A task is the search restricted by constraints: for each cedent, the
        attributes it must start with ('prefix') and the shortest cedent it
        may produce ('min'). The first task has no constraints and covers the
        whole search.

        All waiting tasks are in a shared queue. Each worker process takes
        one task, runs the normal search under its constraints, then takes the
        next. When no task is waiting or running, the main process stops the
        workers and collects their rules (see _run_parallel).

        The tasks are not prepared in advance; they are created while the
        search runs, by this function. Whenever the search is about to choose
        the next attribute of a cedent, it passes the possible attributes
        here. The current task keeps the first one, and every other one
        becomes a new task in the queue: "the same as this task, but this
        cedent starts with that attribute".

        Example: a cedent that can use attributes A, B, C, searched by the
        first task. At the first choice the task keeps A and creates the tasks
        "starts with B" and "starts with C". At the next choice (after A) it
        keeps B and creates "starts with A, C". The four tasks together cover
        every cedent exactly once:
            "A alone, or A, B, ..."   "A, C, ..."   "B, ..."   "C, ..."

        Rules that keep the tasks from overlapping or doing double work:

        1. 'min' of a new task is the number of attributes in its prefix. The
           task "starts with A, C" must not produce the cedent "A" alone,
           because the task that kept A already produces it.

        2. The decision at one place (cedent and position) is made once per
           task. The search returns to the same position for every category
           combination of the attributes chosen before it. If it split again
           at a later visit, the new task would not know which category
           combinations were already done here and would repeat them, so
           rules would be found twice.

        3. A task splits only while fewer than _SPLIT_DEPTH_CAP attributes of
           the cedent are fixed by splitting; below that it explores all
           remaining choices itself. The count is kept separately for each
           cedent. A cedent that is searched early (e.g. succ, which is
           searched inside every branch of ante) would otherwise use up a
           common limit before ante is reached, and the work would be shared
           out unevenly.

        Splitting happens whether or not workers are busy, so that many tasks
        are in the queue from the start and every worker finds work at once.

        :param str ced_type: type of the cedent being generated
        :param int depth: number of attributes already chosen in that cedent
        :param list candidates: attribute indices that may be chosen next
        :return list: the candidates this task explores itself: only the
            first one if a split happened, otherwise all of them
        """
        if _task_queue is None or len(candidates) <= 1:
            return candidates
        key = (ced_type, depth)
        if key in self._split_decided:
            return candidates
        self._split_decided.add(key)
        prefix_so_far = self._split_constraints.get(ced_type, {}).get('prefix', ())
        if len(prefix_so_far) >= _SPLIT_DEPTH_CAP:
            return candidates
        with _tasks_in_flight.get_lock():
            for extra in candidates[1:]:
                new_prefix = prefix_so_far + (extra,)
                new_constraints = dict(self._split_constraints)
                new_constraints[ced_type] = {'prefix': new_prefix, 'min': len(new_prefix)}
                _tasks_in_flight.value += 1
                _task_queue.put(new_constraints)
        self._split_constraints[ced_type] = {'prefix': prefix_so_far + (candidates[0],), 'min': 1}
        return [candidates[0]]

    def _run_parallel(self, n_workers):
        global _parallel_instance, _task_queue, _result_queue
        global _tasks_in_flight, _workers_idle, _completed_tasks
        global _parallel_n_workers
        _parallel_instance = self
        _parallel_n_workers = n_workers

        ctx = multiprocessing.get_context('fork')
        _task_queue = ctx.SimpleQueue()
        _result_queue = ctx.SimpleQueue()
        _tasks_in_flight = ctx.Value('i', 1)
        _workers_idle    = ctx.Value('i', 0)
        _completed_tasks = ctx.Value('i', 0)
        _task_queue.put({})   # root task: nothing fixed yet, whole tree to explore
        procs = [ctx.Process(target=_adaptive_worker) for _ in range(n_workers)]
        for p in procs:
            p.start()
        if self.options['progressbar']:
            widgets = [progressbar.Percentage(), progressbar.Bar(), progressbar.Timer()]
            bar = progressbar.ProgressBar(widgets=widgets, max_value=100, fd=sys.stdout).start()
            bar.update(0)
        while True:
            with _tasks_in_flight.get_lock():
                if _tasks_in_flight.value == 0:
                    break
            if self.options['progressbar']:
                done  = _completed_tasks.value
                total = done + _tasks_in_flight.value
                bar.update(min(100, int(100 * done / max(total, 1))))
            time.sleep(0.5)
        if self.options['progressbar']:
            bar.update(100)
            bar.finish()
        for _ in range(n_workers):
            _task_queue.put(None)
        rule_id = 1
        for _ in range(n_workers):
            rulelist, cnt, valid, ver = _result_queue.get()
            for rule in rulelist:
                rule['rule_id'] = rule_id
                rule_id += 1
            self.rulelist.extend(rulelist)
            self.stats['total_cnt'] += cnt
            self.stats['total_valid'] += valid
            self.stats['total_ver'] += ver
        for p in procs:
            p.join()
        self._split_constraints = {}
        self._split_decided = set()
        # Reset so a later serial call in this same process doesn't see a stale
        # non-None _task_queue and mistake itself for a parallel worker.
        _parallel_instance = None
        _task_queue = None
        _result_queue = None
        _tasks_in_flight = None
        _workers_idle = None
        _completed_tasks = None
        _parallel_n_workers = None



_parallel_instance  = None
_task_queue         = None  # SimpleQueue of constraint dicts; None sentinel tells worker to exit
_result_queue       = None  # SimpleQueue of (rulelist, cnt, valid, ver) per worker
_tasks_in_flight    = None  # Value('i'): tasks queued + running (decremented on completion)
_workers_idle       = None  # Value('i'): workers currently waiting for a task (maintained, not read anywhere yet)
_completed_tasks    = None  # Value('i'): tasks fully completed (for progress bar)
_parallel_n_workers = None  # int: total worker count (set, not read anywhere yet)
_SPLIT_DEPTH_CAP    = 2     # max attributes fixed by splitting, counted separately for each cedent of a task

def _adaptive_worker():
    clm = _parallel_instance
    clm.rulelist = []
    clm.stats['total_cnt'] = 0
    clm.stats['total_valid'] = 0
    clm.stats['total_ver'] = 0
    clm.options['progressbar'] = False
    while True:
        with _workers_idle.get_lock():
            _workers_idle.value += 1
        constraints = _task_queue.get()          # blocks until a task or sentinel arrives
        with _workers_idle.get_lock():
            _workers_idle.value -= 1
        if constraints is None:
            break
        clm._split_constraints = constraints
        clm._split_decided = set()
        clm._start_cedent(clm.task_actinfo, 0, 100)
        with _completed_tasks.get_lock():
            _completed_tasks.value += 1
        with _tasks_in_flight.get_lock():
            _tasks_in_flight.value -= 1
    _result_queue.put((clm.rulelist, clm.stats['total_cnt'],
                       clm.stats['total_valid'], clm.stats['total_ver']))

