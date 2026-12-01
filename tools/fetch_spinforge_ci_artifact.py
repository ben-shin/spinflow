"""Fetch one exact CI kit via REST, without forwarding credentials on redirect."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time


def validate_metadata(metadata, receipt, artifact_id, run_id, commit):
    if (type(artifact_id) is not int or artifact_id <= 0 or type(run_id) is not int or run_id <= 0 or
            re.fullmatch('[a-f0-9]{40}', commit) is None or
            re.fullmatch(r'spinforge-user-test-cp31[23]\.zip', receipt.get('archive','')) is None or
            type(receipt.get('archive_bytes')) is not int or not 0 < receipt['archive_bytes'] <= 1 << 30 or
            re.fullmatch('[a-f0-9]{64}', receipt.get('archive_sha256','')) is None):
        raise ValueError('Malformed exact CI artifact request/build receipt')
    expected = {'id': artifact_id, 'name': receipt['archive'],
                'size_in_bytes': receipt['archive_bytes'],
                'digest': 'sha256:'+receipt['archive_sha256'], 'expired': False}
    if any(metadata.get(key) != value for key, value in expected.items()):
        raise ValueError('Artifact identity/name/size/digest differs from the build receipt')
    run = metadata.get('workflow_run', {})
    if run.get('id') != run_id or run.get('head_sha') != commit or receipt.get('source_commit') != commit:
        raise ValueError('Artifact parent run/commit differs from the tested candidate')


def fetch(artifact_id, run_id, commit, receipt_path, destination):
    receipt = json.loads(Path(receipt_path).read_text())
    destination = Path(destination).absolute()
    if destination.exists() or destination.is_symlink():
        raise ValueError('Downloaded kit directory must be new')
    token = os.environ.get('GH_TOKEN')
    if not token:
        raise ValueError('The scoped workflow token is required')
    base = f'https://api.github.com/repos/ben-shin/spinflow/actions/artifacts/{artifact_id}'
    # curl's normal redirect policy removes Authorization on host changes.
    # Never use --location-trusted or log commands/headers/signed URLs.
    common = ['curl', '--silent', '--show-error', '--fail', '--max-time', '120',
              '--header', f'Authorization: Bearer {token}',
              '--header', 'Accept: application/vnd.github+json']
    metadata = None
    for attempt in range(5):
        response = subprocess.run([*common, base], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if response.returncode == 0:
            metadata = json.loads(response.stdout)
            break
        if attempt < 4:
            time.sleep(2)
    if metadata is None:
        raise ValueError('Exact artifact metadata was unavailable after five bounded REST attempts')
    validate_metadata(metadata, receipt, artifact_id, run_id, commit)
    destination.mkdir(parents=True)
    target = destination/receipt['archive']
    with target.open('xb') as output:
        response = subprocess.run([*common, '--location', '--retry', '3', '--retry-delay', '2',
                                   base+'/zip'], stdout=output, stderr=subprocess.PIPE)
    if response.returncode:
        raise ValueError('Artifact transfer failed; partial new file retained')
    with target.open('rb') as stream:
        sha = hashlib.file_digest(stream, 'sha256').hexdigest()
    if target.stat().st_size != receipt['archive_bytes'] or sha != receipt['archive_sha256']:
        raise ValueError('Downloaded raw ZIP bytes differ from the build receipt; file retained')
    proof = {'artifact_id': artifact_id, 'run_id': run_id, 'source_commit': commit,
             'name': target.name, 'bytes': target.stat().st_size, 'sha256': sha,
             'transport': 'GitHub REST exact ID; normal curl redirect credential isolation'}
    with (destination/'download-proof.json').open('x', encoding='utf-8') as output:
        output.write(json.dumps(proof, indent=2, sort_keys=True)+'\n')
    return proof


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifact-id', type=int, required=True)
    parser.add_argument('--run-id', type=int, required=True)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--receipt', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(fetch(args.artifact_id, args.run_id, args.commit, args.receipt, args.output)))
    except (ValueError, OSError) as exc:
        parser.exit(2, f'Exact CI artifact fetch stopped: {exc}\n')


if __name__ == '__main__':
    main()
