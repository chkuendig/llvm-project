"""Reconstruct the exact local review commit without updating a source ref."""
import hashlib
import json
import subprocess
from pathlib import Path

m = json.loads(Path('matrix.json').read_text())
results = Path('results')
results.mkdir()
git = ['git', '-C', 'src']


def output(*args, **kwargs):
    return subprocess.check_output([*git, *args], **kwargs)


assert output('rev-parse', 'HEAD').decode().strip() == m['start']
assert output('rev-parse', 'HEAD~3').decode().strip() == m['base']
assert hashlib.sha256(Path('revision.diff').read_bytes()).hexdigest() == m['increment_sha256']
output('apply', '--index', '../revision.diff')
tree = output('write-tree', '--missing-ok').decode().strip()
patch = output('hash-object', '-w', '-t', 'commit', '../revision.commit').decode().strip()
assert patch == m['head']
assert output('rev-parse', patch + '^{tree}').decode().strip() == tree
assert output('rev-parse', patch + '^').decode().strip() == m['start']
for base, expected in ((m['base'], m['full_diff_sha256']), (m['start'], m['increment_sha256'])):
    actual = output('diff', '--binary', '--full-index', '--no-renames', '--no-color',
                    '--no-ext-diff', '--no-textconv', base, patch)
    assert hashlib.sha256(actual).hexdigest() == expected
output('checkout', '--detach', patch)
output('checkout', '--detach', m['base'])
assert not output('status', '--porcelain', '--untracked-files=no')
(results / 'source.json').write_text(json.dumps({
    'base': m['base'], 'start': m['start'], 'head': patch, 'head_tree': tree,
    'full_diff_sha256': m['full_diff_sha256'], 'increment_sha256': m['increment_sha256'],
    'controller_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
}, indent=2)+'\n')
