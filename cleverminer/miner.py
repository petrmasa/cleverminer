from .engine.setup import _setup_mixin
from .engine.recursion import _recursion_mixin
from .engine.parallel import _parallel_mixin
from .results import _results_mixin


class cleverminer(_setup_mixin, _recursion_mixin, _parallel_mixin, _results_mixin):
    """
    Enhanced Association Rule Mining (eARM, GUHA-style rule mining): 4ftMiner, CFMiner, SD4ftMiner,
    UICMiner. See https://cleverminer.org for details.
    """
