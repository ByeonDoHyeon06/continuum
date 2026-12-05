"""M0 local feasibility only; no provider access or external dependencies."""
import json
import os
import platform
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time


def startup(command, count=25):
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    samples = []
    for _ in range(count):
        start = time.perf_counter_ns()
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        samples.append((time.perf_counter_ns() - start) / 1e6)
    return {"n": count, "median_ms": round(statistics.median(samples), 3),
            "p95_ms": round(sorted(samples)[(95 * count + 99) // 100 - 1], 3)}


def sqlite_probe():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "probe.db")
        a = sqlite3.connect(path, isolation_level=None, timeout=1)
        b = sqlite3.connect(path, isolation_level=None, timeout=1)
        try:
            a.execute("PRAGMA journal_mode=WAL")
            a.execute("PRAGMA synchronous=FULL")
            b.execute("PRAGMA synchronous=FULL")
            a.executescript("CREATE TABLE tasks(id TEXT PRIMARY KEY, revision INTEGER, state TEXT);"
                            "CREATE TABLE wake(id TEXT PRIMARY KEY, generation INTEGER);"
                            "INSERT INTO tasks VALUES('demo',0,'running');")
            a.execute("BEGIN IMMEDIATE")
            a.execute("UPDATE tasks SET state='waiting',revision=1 WHERE id='demo' AND revision=0")
            a.execute("INSERT INTO wake VALUES('demo',1)")
            assert b.execute("SELECT state FROM tasks").fetchone() == ('running',)
            assert b.execute("SELECT count(*) FROM wake").fetchone() == (0,)
            a.execute("ROLLBACK")
            assert b.execute("SELECT state FROM tasks").fetchone() == ('running',)
            assert b.execute("SELECT count(*) FROM wake").fetchone() == (0,)
            a.execute("BEGIN IMMEDIATE")
            a.execute("UPDATE tasks SET state='waiting',revision=1 WHERE id='demo' AND revision=0")
            a.execute("INSERT INTO wake VALUES('demo',1)")
            a.execute("COMMIT")
            assert b.execute("SELECT state FROM tasks").fetchone() == ('waiting',)
            assert b.execute("SELECT count(*) FROM wake").fetchone() == (1,)
            assert b.execute("UPDATE tasks SET state='running' WHERE id='demo' AND revision=0").rowcount == 0
            a.close()
            b.close()
            with sqlite3.connect(path) as reopened:
                assert reopened.execute("SELECT revision,state FROM tasks").fetchone() == (1,'waiting')
                assert reopened.execute("SELECT generation FROM wake").fetchone() == (1,)
            return {"checks_passed": 9, "sqlite_version": sqlite3.sqlite_version}
        finally:
            a.close()
            b.close()


if __name__ == '__main__':
    node = shutil.which('node')
    result = {"os": platform.system(), "machine": platform.machine(), "python": platform.python_version(),
              "python_startup": startup([sys.executable, '-c', 'import json,sqlite3; print(json.dumps({"ok":True}))']),
              "sqlite": sqlite_probe(),
              "agent_cli_present": {name: bool(shutil.which(name)) for name in ('codex','claude','gemini')},
              "rustc_present": bool(shutil.which('rustc'))}
    if node:
        result['node'] = subprocess.check_output([node,'--version'],text=True,timeout=5).strip()
        result['node_startup'] = startup([node,'-e','console.log(JSON.stringify({ok:true}))'])
    print(json.dumps(result, indent=2))
