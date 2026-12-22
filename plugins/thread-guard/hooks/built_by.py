"""Did the installed gate write exactly this brief? A review counts against the brief it read, so one that ends after the plugin
updated is not refused for differing from the new version's text (12-22: a version arrived during an audit, and the finished audit
was refused as "not the standard brief" and paid for again).

When the installed copy of a gate writes a brief, it leaves a file named after the hash of the brief's exact text in the guarded
brief folder, which the session cannot write to. The file holds the session record the brief was cut from: a brief on another
record (--log) is not one on this session's work. Any other copy of the script (a working tree, a file in /tmp) leaves none, nor
does a program that only imports the gate and could have changed it, and a brief with none is compared with the running version's
own text, as before. This stops a slip and an easy way round, not a session that sets out to forge its own record."""
import hashlib, os, sys
PLUGINS = os.path.join(os.path.expanduser('~'), '.claude', 'plugins')


def _mark(text, folder): return os.path.join(folder, 'built-' + hashlib.sha256(text.encode()).hexdigest())


def running(): return os.path.realpath(getattr(sys.modules.get('__main__'), '__file__', None) or '')


def record(gate, text, folder, log=''):
    gate = os.path.realpath(gate)
    if gate.startswith(os.path.realpath(PLUGINS) + os.sep) and running() == gate:
        with open(_mark(text, folder), 'w', encoding='utf-8') as f: f.write(os.path.realpath(log) if log else '')


def genuine(text, folder, log=None):
    """log: the record it must have been cut from ('' for a brief made from none); None asks only who wrote it."""
    try:
        with open(_mark(text, folder), encoding='utf-8') as f: on = f.read()
    except OSError: return False
    return bool(text) and (log is None or on == (os.path.realpath(log) if log else ''))
