"""dup(x): a full copy of plain data (dicts, lists, numbers, text), the same result as copy.deepcopy in under half the time. The model engine
copies its inputs several times for each value, which was about half of its time (2026-12-25). Anything pickle can't take goes to deepcopy."""
import copy, pickle


def dup(x):
    try: return pickle.loads(pickle.dumps(x, pickle.HIGHEST_PROTOCOL))
    except Exception: return copy.deepcopy(x)  # caught: an object pickle can't copy (a function, an open file); deepcopy settles it
