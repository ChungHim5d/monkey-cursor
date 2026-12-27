"""CPU used over N seconds, as % of one core: Punch, the WebKit processes and WindowServer."""
import subprocess, sys, time

def snap():
    out = subprocess.run(['ps', '-Ao', 'pid=,time=,comm='], capture_output=True, text=True).stdout
    found = {}
    for line in out.splitlines():
        pid, cpu, comm = line.split(None, 2)
        name = comm.rsplit('/', 1)[-1]
        group = ('punch' if name == 'monkey-cursor' else 'webkit' if name.startswith('com.apple.WebKit')
                 else 'windowserver' if name == 'WindowServer' else None)
        if group:
            secs = 0.0
            for part in cpu.split(':'):
                secs = secs * 60 + float(part)
            found[pid] = (group, secs)
    return found

a, t = snap(), time.time()
time.sleep(float(sys.argv[1]))
b, t = snap(), time.time() - t
total = dict.fromkeys(('punch', 'webkit', 'windowserver'), 0.0)
for pid, (group, secs) in b.items():
    total[group] += secs - a.get(pid, (group, 0.0))[1]
print(' '.join(f'{k}={v / t * 100:.1f}%' for k, v in total.items()), f'sum={sum(total.values()) / t * 100:.1f}%')
