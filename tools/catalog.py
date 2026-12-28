"""Read the game's loc files and the translation table, and write a translated loc file."""
import csv
import hashlib
import re

ENTRY = re.compile(r'^(?P<head>\s*(?P<name>\w+)(?P<plat>\s*<[^>]*>)?\s*=\s*")(?P<text>(?:[^"\\]|\\.)*)(?P<tail>".*)$')
PLACEHOLDER = re.compile(r'\$\w+\$|\$\(\w+\)')
FIELDS = ['id', 'role', 'source_sha256', 'target']


def entry_id(match):
    plat = match['plat']
    return match['name'] + (' ' + plat.strip() if plat else '')


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def parse_loc(text):
    """Return {id: raw text}; a line that has '=' but is not an entry is an error."""
    out = {}
    for number, line in enumerate(text.splitlines(), 1):
        m = ENTRY.match(line)
        if not m:
            if line.strip() and not line.strip().startswith('//'):
                raise ValueError(f'line {number}: cannot parse {line!r}')
            continue
        key = entry_id(m)
        if key in out:
            raise ValueError(f'line {number}: duplicate id {key}')
        out[key] = m['text']
    return out


def load_table(path):
    with open(path, encoding='utf-8', newline='') as f:
        rows = list(csv.DictReader(f, delimiter='\t', quoting=csv.QUOTE_NONE))
    table = {}
    for row in rows:
        if row['id'] in table:
            raise ValueError(f'duplicate id {row["id"]}')
        table[row['id']] = row
    return table


def sentence_problems(text):
    """A sentence with no comma must not end in a full stop (interface text)."""
    bad = []
    for part in re.findall(r'[^。！？]*[。！？]|[^。！？]+$', text):
        if part.endswith('。') and not re.search('[，、,]', part):
            bad.append(part)
    return bad


def check(source, table):
    problems = []
    for key in source.keys() - table.keys():
        problems.append(f'{key}: missing translation')
    for key in table.keys() - source.keys():
        problems.append(f'{key}: not in the game file')
    for key in source.keys() & table.keys():
        src, row = source[key], table[key]
        dst = row['target']
        if row['source_sha256'] != sha(src):
            problems.append(f'{key}: source text changed, review the translation')
        if not dst.strip():
            problems.append(f'{key}: empty translation')
        if sorted(PLACEHOLDER.findall(src)) != sorted(PLACEHOLDER.findall(dst)):
            problems.append(f'{key}: placeholders differ')
        # training texts are drawn line by line, centred, and may use fewer lines
        if ('\\n' in src) != ('\\n' in dst) or src.count('\\n') < dst.count('\\n'):
            problems.append(f'{key}: line breaks differ')
        if re.search(r'"|\\(?!n)', dst):
            problems.append(f'{key}: quote or unknown escape')
        if '—' in dst:
            problems.append(f'{key}: dash is not allowed')
        if row['role'] == 'other':
            for part in sentence_problems(dst):
                problems.append(f'{key}: full stop after a sentence without a comma: {part}')
    return sorted(problems)


def translate_loc(text, table):
    """Replace only the quoted text, so comments, order and spacing stay as they are."""
    out = []
    for line in text.splitlines(keepends=True):
        body = line.rstrip('\r\n')
        m = ENTRY.match(body)
        if m:
            line = m['head'] + table[entry_id(m)]['target'] + m['tail'] + line[len(body):]
        out.append(line)
    return ''.join(out)
