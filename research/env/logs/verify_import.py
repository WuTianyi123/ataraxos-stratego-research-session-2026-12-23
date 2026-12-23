import sys, types

# --- optional-dep shim: pyengine.utils.__init__ -> multi_counter -> wandb ---
try:
    import wandb  # noqa: F401
except Exception as e:
    print("[shim] wandb missing:", type(e).__name__, e)
    sys.modules["wandb"] = types.ModuleType("wandb")

from pyengine.utils import get_pystratego
p = get_pystratego()
print("pystratego loaded from:", getattr(p, "__file__", p))
print("NUM_ACTIONS:", p.NUM_ACTIONS)
print("NUM_PIECE_TYPES:", p.NUM_PIECE_TYPES)
print("NUM_BOARD_STATE_CHANNELS:", p.NUM_BOARD_STATE_CHANNELS)
print("ResetBehavior members:", [n for n in dir(p.ResetBehavior) if not n.startswith("_")])
print("has StrategoRolloutBuffer:", hasattr(p, "StrategoRolloutBuffer"))
print("has PieceArrangementGenerator:", hasattr(p, "PieceArrangementGenerator"))
print("util funcs:", [n for n in dir(p.util) if not n.startswith("_")])
