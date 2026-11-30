"""Runs timed animations. An animation is any object with `update(dt) -> bool` (True when finished)."""


class Timed:
    """Base for animations with an optional start delay and a fixed duration.

    Subclasses implement apply(eased_progress); `easing` shapes the progress curve."""

    def __init__(self, duration, easing, delay=0.0):
        self.duration = max(float(duration), 1e-6)
        self.easing = easing
        self.delay = float(delay)
        self.elapsed = 0.0
        self.finished = False

    def apply(self, progress):
        raise NotImplementedError

    def update(self, dt):
        if self.finished:
            return True
        self.elapsed += dt
        t = (self.elapsed - self.delay) / self.duration
        t = min(max(t, 0.0), 1.0)
        self.apply(self.easing(t))
        self.finished = t >= 1.0
        return self.finished


class Animator:
    def __init__(self):
        self._running = []

    def add(self, animation):
        self._running.append(animation)
        return animation

    def update(self, dt):
        # Animations added while these run (like a Wait whose callback adds the next Wait) start next frame.
        # Otherwise they'd get this frame's dt too, and after a stall (a big dt) a chain of Waits would all
        # finish at once in a single frame.
        running = self._running
        self._running = []
        still_running = [a for a in running if not a.update(dt)]
        self._running = still_running + self._running

    @property
    def busy(self):
        return bool(self._running)
