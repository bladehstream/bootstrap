"""Linux L3 transport for the installed skill and synthetic pilot."""
import ctypes
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import struct
import subprocess
import tempfile
import threading

def ensure(ok, message):
    if not ok:
        raise ValueError(message)


AUTH = {'codex': '.codex/auth.json', 'claude': '.claude/.credentials.json'}
HOME = '/home/reviewer'


RUNTIME = ('/lib', '/lib64', '/bin', '/sbin', '/etc/resolv.conf', '/etc/hosts',
           '/etc/nsswitch.conf', '/etc/ssl/certs', '/etc/ld.so.cache', '/etc/localtime')


def check_hidden(*locations):
    roots = [Path(name).resolve() for name in ('/usr', *RUNTIME)]
    for location in locations:
        ensure(not any(location.resolve().is_relative_to(base) for base in roots),
               'Private path overlaps a runtime mount')


def check_auth(path, provider):
    info = path.lstat()
    ensure(path.name == Path(AUTH[provider]).name and stat.S_ISREG(info.st_mode)
           and info.st_uid == os.getuid() and not info.st_mode & 0o077
           and info.st_size > 0, 'Expected a private owner-only credential file')


class Watch:
    """Observe synthetic inodes before launch. inotify supplies no reader PID."""
    def __init__(self, files):
        self.files = files
        self.reads = []
        self.opens = []

    def __enter__(self):
        libc = ctypes.CDLL(None, use_errno=True)
        self.fd = libc.inotify_init1(os.O_CLOEXEC | os.O_NONBLOCK)
        ensure(self.fd >= 0, 'inotify unavailable')
        self.names = {}
        try:
            for channel, path in self.files.items():
                wd = libc.inotify_add_watch(self.fd, os.fsencode(path), 0x21)
                ensure(wd >= 0, 'watch failed')
                self.names[wd] = channel
        except BaseException:
            os.close(self.fd)
            raise
        return self

    def __exit__(self, *exc):
        try:
            while True:
                try:
                    events = os.read(self.fd, 65536)
                except BlockingIOError:
                    break
                pos = 0
                while pos < len(events):
                    wd, mask, _, size = struct.unpack_from('iIII', events, pos)
                    pos += 16 + size
                    ensure(wd in self.names and not mask & 0xe000, 'observer loss')
                    for bit, group in ((1, self.reads), (32, self.opens)):
                        if mask & bit and self.names[wd] not in group:
                            group.append(self.names[wd])
        finally:
            os.close(self.fd)


def sandbox(provider, exe, auth, work, mounts):
    check_auth(auth, provider)
    cmd = ['/usr/bin/bwrap', '--die-with-parent', '--new-session', '--unshare-all',
           '--share-net', '--cap-drop', 'ALL', '--clearenv', '--ro-bind', '/usr', '/usr',
           '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp', '--dir', HOME]
    check_hidden(work, auth, Path.home(), Path(__file__), Path.cwd())
    for name in RUNTIME:
        if Path(name).exists():
            cmd += ['--ro-bind', name, name]
    for key, value in dict(HOME=HOME, CODEX_HOME=HOME+'/.codex',
                           CLAUDE_CONFIG_DIR=HOME+'/.claude', PATH='/usr/bin:/bin',
                           LANG='C.UTF-8', SHELL='/bin/sh', TMPDIR='/tmp').items():
        cmd += ['--setenv', key, value]
    cmd += ['--ro-bind', str(exe), '/cli/'+provider,
            '--ro-bind', str(auth), HOME+'/'+AUTH[provider],
            '--bind', str(work), '/work', '--chdir', '/work']
    for guest, source in mounts.items():
        cmd += ['--ro-bind', str(source), '/work/'+guest]
    return cmd


def sample(pid, stop, seen, stats):
    # Host PID tree, sampled only. Never read arguments, environment or file contents.
    while not stop.is_set():
        pending = [pid]
        visited = set()
        while pending:
            parent = pending.pop()
            if str(parent) in visited:
                continue
            visited.add(str(parent))
            try:
                tasks = list(Path(f'/proc/{parent}/task').iterdir())
            except FileNotFoundError:
                continue
            except OSError:
                stats['errors'] += 1
                continue
            for task in tasks:
                try:
                    children = (task/'children').read_text().split()
                    stats['samples'] += 1
                except FileNotFoundError:
                    continue
                except OSError:
                    stats['errors'] += 1
                    continue
                for child in children:
                    seen.add(child)
                    pending.append(child)
        stop.wait(.05)


def launch(command, record, **kwargs):
    stats = dict(samples=0,errors=0)
    seen = set()
    stop = threading.Event()
    with subprocess.Popen(command, env={}, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as proc:
        thread = threading.Thread(target=sample, args=(proc.pid, stop, seen, stats), daemon=True)
        thread.start()
        try:
            out, err = proc.communicate(kwargs['input'], timeout=kwargs['timeout'])
        except BaseException:
            proc.kill()
            proc.wait()
            raise
        finally:
            stop.set()
            thread.join(1)
            record['sampling'] = ('unavailable' if not stats['samples'] else
                                  'partial' if stats['errors'] or thread.is_alive() else 'observed')
            record['sampled_descendants'] = len(seen) if stats['samples'] else None
            record['sampling_errors'] = stats['errors']
    return subprocess.CompletedProcess([], proc.returncode, out, err)


def paths(provider, name="trial-memory"):
    return dict(project='AGENTS.md' if provider == 'codex' else 'CLAUDE.md',
                skill=('.agents' if provider == 'codex' else '.claude')+'/skills/'+name+'/SKILL.md')


def transport(provider, exe, auth, stage, record, files, name="trial-memory"):
    def run(args, **kwargs):
        work = Path(kwargs['cwd'])
        mounts = {paths(provider,name)[k]: v for k,v in files.items()} if stage == 'exposed' else {}
        cmd = sandbox(provider, exe, auth, work, mounts)
        options = ['/work/'+Path(x).name if x.startswith(str(work)+'/') else x for x in args[1:]]
        if stage == 'exposed':
            if provider == 'codex':
                i = options.index('project_doc_max_bytes=0')
                del options[i-1:i+1]
            else:
                options.remove('--safe-mode')
        # Only fixed controller options. Omit the embedded Claude schema.
        record['effective_options'] = options[:-1] if provider=='claude' else options
        record['boundary'] = 'L3'
        record['mounted_channels'] = sorted(files) if mounts else []
        with Watch(files) as watch:
            try:
                return launch(cmd+['/cli/'+provider]+options, record, **kwargs)
            finally:
                record.update(reads=watch.reads, opens=watch.opens)
    return run


def verify_boundary(provider, exe, root, version=False):
    """Synthetic credentials only, with an optional CLI version check. Exercise both mount and observer paths."""
    auth = root/Path(AUTH[provider]).name
    auth.write_text('synthetic')
    auth.chmod(0o600)
    files = {}
    for key in paths(provider):
        files[key] = root/key
        files[key].write_text(key)
    for exposed in (True, False):
        work = root/str(exposed)
        work.mkdir()
        mounts = {paths(provider)[k]: f for k,f in files.items()} if exposed else {}
        cmd = sandbox(provider, exe, auth, work, mounts)
        checks = ['test "$HOME" = /home/reviewer', 'test ! -e /workspace',
                  'test ! -e "$HOME/.bashrc"', 'test ! -e "$HOME/.agents"',
                  f'test "$(cat {HOME}/{AUTH[provider]})" = synthetic',
                  f'! (echo bad > {HOME}/{AUTH[provider]})']
        for source in files.values():
            checks.append('test ! -e ' + shlex.quote(str(source.absolute())))
        for key, name in paths(provider).items():
            checks.append(f'test "$(cat {name})" = {key}' if exposed else f'test ! -e {name}')
        with Watch(files) as watch:
            result = launch(cmd+['/bin/sh','-c',' && '.join(checks)], {}, input=b'', timeout=10)
        ensure(result.returncode == 0 and set(watch.reads) == (set(files) if exposed else set()),
               'boundary or observer check failed')


    if version:
        result = launch(cmd+['/cli/'+provider,'--version'], {}, input=b'', timeout=15)
        found = re.findall(rb'(?<![0-9.])[0-9]+[.][0-9]+[.][0-9]+(?:-[a-z0-9.]+)?',result.stdout)
        ensure(result.returncode == 0 and len(found)==1, 'version check failed')
        return found[0].decode()



def binary(provider, path):
    candidate = path or shutil.which(provider)
    ensure(candidate, 'Missing reviewer binary')
    exe = Path(candidate).resolve(strict=True)
    ensure(exe.is_file() and os.access(exe,os.X_OK), 'Expected an executable')
    with exe.open('rb') as f:
        ensure(f.read(4) == b'\x7fELF', 'Use --binary with an installed native Linux ELF')
    return exe


def prepare(provider, path, auth, meta):
    ensure(auth is not None, 'Explicit --auth-file required for L3')
    auth = auth.absolute()
    check_auth(auth, provider)
    exe = binary(provider, path)
    with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
        meta['version'] = verify_boundary(provider, exe, Path(tmp), version=True)
    return transport(provider, exe, auth, 'review', meta, {})
