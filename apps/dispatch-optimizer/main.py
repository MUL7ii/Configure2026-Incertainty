from transform import DispatchOptimizer

from clm_shared.netload import load_default_network
from clm_shared.runner import main_from_env

if __name__ == "__main__":
    main_from_env(lambda: DispatchOptimizer(load_default_network()))
