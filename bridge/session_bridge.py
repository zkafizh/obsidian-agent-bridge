"""Explicit, local interchange of reviewed checkpoints. Never opens an agent store.

Portable build (obsidian-agent-bridge): the Sessions root is configurable via
--root, OAB_SESSIONS_ROOT, or OAB_VAULT_ROOT (uses <vault>/Sessions). Default
remains this file's directory, so a copy placed in <vault>/Sessions/ works
unchanged. All other validation/publication logic is the verified original.
"""

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parent
_ROOT_OVERRIDE = None
_VAULT_OVERRIDE = None
_ROOT_IS_DEFAULT = True


def root() -> Path:
    return _ROOT_OVERRIDE if _ROOT_OVERRIDE is not None else ROOT


def vault():
    """Authorized vault root, or None when it is not unambiguous.

    Phase 4.2 (C2): a directory merely *named* Sessions proves nothing about
    the real vault. The only trusted inference is the bridge's own physical
    location (no --root/OAB_SESSIONS_ROOT override) sitting in a Sessions
    directory. Any custom sessions root requires an explicit --vault-root or
    OAB_VAULT_ROOT; otherwise save/export fail closed.
    """
    if _VAULT_OVERRIDE is not None:
        return _VAULT_OVERRIDE
    if _ROOT_IS_DEFAULT:
        resolved = root().resolve()
        if resolved.name.lower() == 'sessions':
            return resolved.parent
    return None
VERSION = 1
CHECKPOINT_LIMIT = 48 * 1024
TRANSCRIPT_LIMIT = 1024 * 1024
AGENTS = ('dsh', 'omp')
IDENTITY = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}\Z')
CHECKPOINT_ID = re.compile(r'\d{8}T\d{12}Z-(dsh|omp)-[0-9a-f]{32}\Z')
LIST_FIELDS = ('requirements', 'decisions', 'completed', 'pending', 'modified_files')
INPUT_FIELDS = frozenset(('source_agent', 'source_session_id', 'project', 'working_directory',
                          'summary', 'errors', 'next_action', *LIST_FIELDS))
SUSPICIOUS = re.compile(
    r'-----BEGIN [^-\r\n]*PRIVATE KEY-----|'
    r'\b(?:Bearer|Basic)\s+[A-Za-z0-9._+/=-]{10,}|'
    r'\b(?:sk-[A-Za-z0-9_-]{16,}|sk_[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{16,}|'
    r'github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{20,}|npm_[A-Za-z0-9]{36,}|'
    r'hf_[A-Za-z0-9]{30,}|AIza[A-Za-z0-9_-]{35}|dckr_pat_[A-Za-z0-9_-]{20,}|'
    r'xox[baprs]-[A-Za-z0-9-]{12,}|(?:AKIA|ASIA)[A-Z0-9]{16}|'
    r'eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,})\b|'
    r'\b(?:[a-z][a-z0-9_]*_api_key|api[_ -]?key|client[_ -]?secret|password|passwd|(?:access|refresh|auth|session)[_ -]?token|'
    r'authorization|set-cookie|cookie)\s*["\']?\s*[:=]\s*["\']?[A-Za-z0-9._~+/=:@-]{4,}|'
    r'<\s*/?\s*(?:analysis|think|thinking|reasoning|tool_result|tool_call|tool_use|function_call|system|developer)\b', re.I
)


class BridgeError(Exception):
    pass


def exact(value, fields, label):
    if not isinstance(value, dict) or value.keys() != fields:
        raise BridgeError(f'{label}: unexpected or missing fields.')


def text(value, label, limit, multiline=False):
    if type(value) is not str or not value.strip() or len(value) > limit:
        raise BridgeError(f'{label}: invalid text or length.')
    if any(ord(c) < 32 and not (multiline and c in '\n\r\t') for c in value):
        raise BridgeError(f'{label}: control characters are not allowed.')
    if SUSPICIOUS.search(value):
        raise BridgeError(f'{label}: possible secret or internal trace; review and redact before saving.')
    return value.strip()


def relative(value):
    parts = value.split('/')
    if any(not p or p in ('.', '..') or p.endswith(('.', ' ')) for p in parts) or re.search(r'[\\:<>"|?*]', value):
        raise BridgeError('Use a project-relative reference with forward slashes and no traversal.')


def small_list(value, label):
    if type(value) is not list or len(value) > 32:
        raise BridgeError(f'{label}: expected a list of at most 32 entries.')
    return value


def validate_input(record):
    exact(record, INPUT_FIELDS, 'Checkpoint')
    out = {}
    agent = record['source_agent']
    if agent not in AGENTS:
        raise BridgeError('source_agent must be dsh or omp.')
    out['source_agent'] = agent
    identity = text(record['source_session_id'], 'source_session_id', 128)
    if not IDENTITY.fullmatch(identity):
        raise BridgeError('source_session_id must be the native session identifier, not a path.')
    out['source_session_id'] = identity
    out['project'] = text(record['project'], 'project', 100)
    cwd = text(record['working_directory'], 'working_directory', 400)
    prefix, sep, rest = cwd.partition(':/')
    if sep != ':/' or prefix not in ('vault', 'home'):
        raise BridgeError('working_directory must use vault:/ or home:/, not a machine-specific absolute path.')
    if rest:
        relative(rest)
    out['working_directory'] = cwd
    out['summary'] = text(record['summary'], 'summary', 2400, multiline=True)
    for key in LIST_FIELDS:
        values = [text(x, key, 480) for x in small_list(record[key], key)]
        if key == 'modified_files':
            for value in values:
                relative(value)
        out[key] = values
    out['errors'] = []
    for problem in small_list(record['errors'], 'errors'):
        exact(problem, {'error', 'attempts'}, 'Error entry')
        out['errors'].append({'error': text(problem['error'], 'error', 480),
                              'attempts': [text(x, 'attempt', 480) for x in small_list(problem['attempts'], 'attempts')]})
    out['next_action'] = text(record['next_action'], 'next_action', 720, multiline=True)
    return out


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise BridgeError('Input contains duplicate JSON keys.')
        result[key] = value
    return result


def decode(raw, limit):
    if len(raw) > limit:
        raise BridgeError('Input exceeds the size limit.')
    try:
        return json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_keys)
    except (ValueError, RecursionError):
        raise BridgeError('Expected valid UTF-8 JSON.') from None


def plain_path(path, *, directory=False):
    st = path.lstat()
    reparse = getattr(st, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)
    matcher = stat.S_ISDIR if directory else stat.S_ISREG
    if reparse or not matcher(st.st_mode):
        raise BridgeError('Bridge paths must be ordinary files or directories, not links or special files.')


def read_file(path, limit):
    plain_path(path)
    with path.open('rb') as f:
        return decode(f.read(limit + 1), limit)


def input_data(name, limit):
    if name == '-':
        return decode(sys.stdin.buffer.read(limit + 1), limit)
    path = Path(name)
    resolved = path.resolve()
    guarded = [root()]
    guard_vault = vault()
    if guard_vault is not None:
        guarded.append(guard_vault)
    inside = any(resolved.is_relative_to(base.resolve()) for base in guarded)
    if path.suffix != '.json' or inside:
        raise BridgeError('Use stdin or a reviewed .json input file outside the vault, not a native session export.')
    return read_file(path, limit)


def store(name, make=False):
    path = root() / name
    if make:
        path.mkdir(exist_ok=True)
    try:
        plain_path(path, directory=True)
    except FileNotFoundError:
        return None
    return path


def publish(path, payload):
    fd, tmp = tempfile.mkstemp(prefix='.session-bridge-', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as file:
            file.write(payload)
            file.flush()
            os.fsync(file.fileno())
        if os.name == 'nt':
            os.rename(tmp, path)
        else:
            os.link(tmp, path)
    except FileExistsError:
        raise BridgeError('Artifact already exists; no existing file was overwritten.') from None
    finally:
        Path(tmp).unlink(missing_ok=True)


def encode(record):
    return (json.dumps(record, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def read_checkpoint(path):
    payload = read_file(path, CHECKPOINT_LIMIT)
    exact(payload, INPUT_FIELDS | {'checkpoint_id', 'checkpoint_version', 'timestamp'}, 'Saved checkpoint')
    key = payload['checkpoint_id']
    if type(key) is not str or key != path.stem or not CHECKPOINT_ID.fullmatch(key) or type(payload['checkpoint_version']) is not int or payload['checkpoint_version'] != VERSION:
        raise BridgeError('Unsupported checkpoint identity or version.')
    values = validate_input({k: payload[k] for k in INPUT_FIELDS})
    try:
        ts = dt.datetime.strptime(payload['timestamp'], '%Y-%m-%dT%H:%M:%S.%fZ')
    except (TypeError, ValueError):
        raise BridgeError('Invalid checkpoint timestamp.') from None
    if not key.startswith(ts.strftime('%Y%m%dT%H%M%S%fZ-') + values['source_agent'] + '-'):
        raise BridgeError('Checkpoint identity does not match its timestamp or source.')
    return payload


def checkpoints(project=None):
    path = store('checkpoints')
    if path is not None:
        for item in sorted(path.glob('*.json'), reverse=True):
            if CHECKPOINT_ID.fullmatch(item.stem):
                record = read_checkpoint(item)
                if project is None or record['project'].casefold() == project.casefold():
                    yield record


def fetch(key):
    path = store('checkpoints')
    if not CHECKPOINT_ID.fullmatch(key) or path is None:
        raise BridgeError('Use the exact checkpoint ID from list.')
    try:
        return read_checkpoint(path / (key + '.json'))
    except FileNotFoundError:
        raise BridgeError('Checkpoint ID not found.') from None


def transcript(raw):
    exact(raw, {'turns'}, 'Reviewed transcript')
    if type(raw['turns']) is not list or not 1 <= len(raw['turns']) <= 500:
        raise BridgeError('Transcript must contain 1–500 reviewed visible turns.')
    parts = []
    for turn in raw['turns']:
        exact(turn, {'role', 'text'}, 'Visible turn')
        if turn['role'] not in ('user', 'assistant'):
            raise BridgeError('Transcript accepts only visible user and assistant text.')
        content = text(turn['text'], 'visible turn', 64000, multiline=True).replace('\r\n', '\n').replace('\r', '\n')
        fence = '`' * max(3, 1 + max((len(x) for x in re.findall(r'`+', content)), default=0))
        parts.append(f"## {turn['role'].title()}\n\n{fence}text\n{content}\n{fence}\n")
    return parts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    save = sub.add_parser('save', help='Publish a reviewed checkpoint from JSON')
    ls = sub.add_parser('list', help='List metadata only, newest first')
    ls.add_argument('--project')
    ls.add_argument('--limit', type=int, default=20, choices=range(1, 101), metavar='1-100')
    resume = sub.add_parser('resume', help='Read one checkpoint; does not start or switch an agent session')
    resume.add_argument('id', nargs='?')
    resume.add_argument('--latest', action='store_true')
    resume.add_argument('--project')
    export = sub.add_parser('export', help='Publish explicitly reviewed visible turns as Markdown')
    export.add_argument('id')
    for writer in (save, export):
        writer.add_argument('--input', default='-', help='Reviewed UTF-8 JSON file outside vault, or stdin')
        writer.add_argument('--reviewed', action='store_true', help='Confirm text has been reviewed for sharing')
    for sub_parser in (save, ls, resume, export):
        sub_parser.add_argument('--root', help='Sessions directory (overrides $OAB_SESSIONS_ROOT / $OAB_VAULT_ROOT/Sessions; default: this file directory)')
        sub_parser.add_argument('--vault-root', help='Authorized vault root; when set, sessions root must be <vault-root>/Sessions (overrides $OAB_VAULT_ROOT)')
    args = parser.parse_args(argv)
    global _ROOT_OVERRIDE, _VAULT_OVERRIDE, _ROOT_IS_DEFAULT
    if args.root:
        _ROOT_OVERRIDE = Path(args.root).resolve()
        _ROOT_IS_DEFAULT = False
    elif os.environ.get('OAB_SESSIONS_ROOT'):
        _ROOT_OVERRIDE = Path(os.environ['OAB_SESSIONS_ROOT']).resolve()
        _ROOT_IS_DEFAULT = False
    elif os.environ.get('OAB_VAULT_ROOT'):
        _ROOT_OVERRIDE = (Path(os.environ['OAB_VAULT_ROOT']) / 'Sessions').resolve()
        _ROOT_IS_DEFAULT = False
    if args.vault_root:
        _VAULT_OVERRIDE = Path(args.vault_root).resolve()
    elif os.environ.get('OAB_VAULT_ROOT'):
        _VAULT_OVERRIDE = Path(os.environ['OAB_VAULT_ROOT']).resolve()
    try:
        if _VAULT_OVERRIDE is not None:
            sessions_root = root().resolve()
            vault_root = _VAULT_OVERRIDE.resolve()
            if sessions_root == vault_root or not sessions_root.is_relative_to(vault_root):
                raise BridgeError('Sessions root must be a directory inside <vault-root>, not the vault itself.')
        if args.action in ('save', 'export') and not args.reviewed:
            raise BridgeError('Explicit --reviewed is required before writing to the vault.')
        if args.action in ('save', 'export') and vault() is None:
            raise BridgeError('Vault root is ambiguous: pass --vault-root (or set OAB_VAULT_ROOT) explicitly for custom sessions roots.')
        if args.action == 'save':
            record = validate_input(input_data(args.input, CHECKPOINT_LIMIT))
            now = dt.datetime.now(dt.timezone.utc)
            key = now.strftime('%Y%m%dT%H%M%S%fZ-') + record['source_agent'] + '-' + uuid.uuid4().hex
            record.update(checkpoint_version=VERSION, checkpoint_id=key, timestamp=now.strftime('%Y-%m-%dT%H:%M:%S.%fZ'))
            payload = encode(record)
            if len(payload) > CHECKPOINT_LIMIT:
                raise BridgeError('Checkpoint exceeds the size limit.')
            publish(store('checkpoints', make=True) / (key + '.json'), payload)
            result = {'checkpoint_id': key, 'path': f'checkpoints/{key}.json'}
        elif args.action == 'list':
            import itertools
            keys = ('checkpoint_id', 'timestamp', 'project', 'source_agent', 'source_session_id')
            result = [{k: r[k] for k in keys} for r in itertools.islice(checkpoints(args.project), args.limit)]
        elif args.action == 'resume':
            if args.latest and args.id is None and args.project:
                result = next(checkpoints(args.project), None)
                if result is None:
                    raise BridgeError('No checkpoint found for that project.')
            elif args.id and not args.latest and args.project is None:
                result = fetch(args.id)
            else:
                raise BridgeError('Use resume ID or resume --latest --project PROJECT.')
        else:
            record = fetch(args.id)
            parts = transcript(input_data(args.input, TRANSCRIPT_LIMIT))
            header = f"# Reviewed conversation\n\nCheckpoint: `{record['checkpoint_id']}`\n\n"
            payload = (header + '\n'.join(parts)).encode('utf-8')
            if len(payload) > TRANSCRIPT_LIMIT:
                raise BridgeError('Export exceeds the size limit.')
            publish(store('transcripts', make=True) / (args.id + '.md'), payload)
            result = {'checkpoint_id': args.id, 'turns': len(parts), 'path': f'transcripts/{args.id}.md'}
        sys.stdout.buffer.write(encode(result))
        return 0
    except BridgeError as error:
        print(f'Session Bridge: {error}', file=sys.stderr)
    except (OSError, UnicodeError):
        print('Session Bridge: file access, atomic publication, or encoding failed; no existing artifact was overwritten.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
