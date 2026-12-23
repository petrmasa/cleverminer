from .fourft import fourft_miner
from .cf import cf_miner
from .sd4ft import sd4ft_miner
from .uic import uic_miner


MINER_REGISTRY = {
    "4ftMiner": fourft_miner,
    "CFMiner": cf_miner,
    "SD4ftMiner": sd4ft_miner,
    "UICMiner": uic_miner,
}


def get_miner(proc_name, engine):
    if proc_name not in MINER_REGISTRY:
        available = ", ".join(sorted(MINER_REGISTRY))
        print(f"Error: unknown procedure '{proc_name}'. Available procedures: {available}.")
        return None
    return MINER_REGISTRY[proc_name](engine)

