"""Bounded Python example execution using an existing, pinned Docker image.

Only the supplied example is mounted. Never mount the repo, credentials, Docker
socket or host home. A passed example does not validate performance claims or
prove that all of an article's code has been tested.
"""
import datetime as dt
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import tempfile
import uuid

IMAGE = 'sha256:1925663b7d13074f0f36c83a4d7fd6a03393056a897f1da67921291586ace7c1'


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def execute_python(code, expected_stdout, revision_hash, output_dir, timeout=10):
    if not isinstance(code, str) or len(code.encode()) > 65536:
        raise ValueError('Example must be at most 64 KiB')
    if not isinstance(expected_stdout, str) or len(expected_stdout.encode()) > 65536:
        raise ValueError('Expected output must be at most 64 KiB')
    import re
    if not re.fullmatch(r'[a-f0-9]{64}', revision_hash):
        raise ValueError('A full draft revision hash is required')
    if not 1 <= timeout <= 30:
        raise ValueError('Timeout must be 1–30 seconds')
    run_id = 'smkit-verify-' + uuid.uuid4().hex
    directory = Path(output_dir) / run_id
    directory.mkdir(parents=True, mode=0o700)
    (directory / 'example.py').write_text(code)
    (directory / 'expected.txt').write_text(expected_stdout)
    result = {'run_id': run_id, 'image_id': IMAGE, 'revision_hash': revision_hash,
              'code_sha256': digest(code), 'expected_sha256': digest(expected_stdout),
              'started_at': dt.datetime.now(dt.timezone.utc).isoformat(),
              'status': 'HELD', 'reason_code': 'EXECUTION_NOT_STARTED',
              'language': 'python', 'command': ['python3', '-I', '-B', '/work/example.py'],
              'exit_status': None, 'publication_allowed': False}
    def limit_output():
        resource.setrlimit(resource.RLIMIT_FSIZE, (1048576, 1048576))
    try:
        info = subprocess.run(['docker', 'info', '--format', '{{json .}}'],
                              capture_output=True, timeout=10, check=True)
        capabilities = json.loads(info.stdout)
        supported = all(capabilities.get(key) is True for key in
                        ('MemoryLimit', 'PidsLimit', 'CpuCfsQuota'))
    except (OSError, subprocess.SubprocessError, ValueError):
        supported = False
    if not supported:
        result['reason_code'] = 'SANDBOX_RESOURCE_LIMITS_UNAVAILABLE'
        result['finished_at'] = dt.datetime.now(dt.timezone.utc).isoformat()
        (directory/'result.json').write_text(json.dumps(result, indent=2))
        return result
    with tempfile.TemporaryDirectory(prefix='smkit-example-') as staging:
        Path(staging).chmod(0o755)
        example = Path(staging) / 'example.py'
        example.write_text(code); example.chmod(0o444)
        command = ['docker', 'run', '--pull=never', '--rm', '--name', run_id,
                   '--network=none', '--read-only', '--cap-drop=ALL',
                   '--security-opt=no-new-privileges', '--user=65534:65534',
                   '--pids-limit=32', '--memory=256m', '--memory-swap=256m', '--cpus=0.5',
                   '--log-driver=none', '--ulimit=fsize=1048576:1048576',
                   '--tmpfs=/tmp:rw,noexec,nosuid,size=16m',
                   '--mount', f'type=bind,src={staging},dst=/work,readonly',
                   '--workdir=/work', '--entrypoint=python3', IMAGE, '-I', '-B', '/work/example.py']
        result['container_command'] = command
        with (directory/'stdout.txt').open('wb') as out, (directory/'stderr.txt').open('wb') as err:
            try:
                version = subprocess.run(command[:-3] + ['-I', '-V'], capture_output=True,
                                         timeout=5, check=True)
                result['runtime_version'] = version.stdout.decode().strip()
                (directory/'runtime.txt').write_text(result['runtime_version'])
                proc = subprocess.run(command, stdout=out, stderr=err, timeout=timeout,
                                      preexec_fn=limit_output, check=False)
                result['exit_status'] = proc.returncode
                result['reason_code'] = 'EXECUTION_FAILED' if proc.returncode else 'OUTPUT_MISMATCH'
            except subprocess.TimeoutExpired:
                result['reason_code'] = 'EXECUTION_TIMEOUT'
            except OSError:
                result['reason_code'] = 'EXECUTOR_UNAVAILABLE'
            except subprocess.CalledProcessError:
                result['reason_code'] = 'RUNTIME_VERSION_UNAVAILABLE'
            finally:
                # Bounded cleanup only for the generated container name.
                try:
                    subprocess.run(['docker','rm','-f',run_id], capture_output=True, timeout=10)
                except (OSError, subprocess.TimeoutExpired):
                    result['reason_code'] = 'CLEANUP_FAILED'
        stdout = (directory/'stdout.txt').read_text(errors='replace')
        if result['exit_status'] == 0 and result['reason_code'] == 'OUTPUT_MISMATCH' and stdout == expected_stdout:
            result.update(status='EXECUTION_PASSED', reason_code=None)
    result['artifact_hashes'] = {name: hashlib.sha256((directory/name).read_bytes()).hexdigest()
                                 for name in ('example.py','expected.txt','stdout.txt','stderr.txt','runtime.txt')
                                 if (directory/name).exists()}
    result['finished_at'] = dt.datetime.now(dt.timezone.utc).isoformat()
    (directory/'result.json').write_text(json.dumps(result,indent=2))
    return result
