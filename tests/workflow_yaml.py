"""Read workflow steps with the Ruby YAML parser already required by policy tests."""
import json
import re
import subprocess


def workflow(path):
    script = "puts JSON.generate(YAML.safe_load(File.read(ARGV.fetch(0))))"
    return json.loads(subprocess.check_output(['ruby', '-ryaml', '-rjson', '-e', script, str(path)]))


def step_script(path, step_id, *, job=None):
    doc = workflow(path)
    steps = (doc['jobs'][job] if job else doc['runs'])['steps']
    matches = [step for step in steps if step.get('id') == step_id]
    if len(matches) != 1:
        raise AssertionError(f'{path}: expected one step with id {step_id}')
    return matches[0]['run']


def embedded_python(path, step_id, *, job=None):
    """Only accept one isolated interpreter with a quoted, literal heredoc."""
    lines = step_script(path, step_id, job=job).strip().splitlines()
    header = re.fullmatch(r"""python3\s+-I\s+-\s*<<\s*(['"])(\w+)\1\s*""", lines[0])
    if not header or lines[-1] != header[2] or header[2] in lines[1:-1]:
        raise AssertionError(f'{path}: expected one Python heredoc in {step_id}')
    return compile('\n'.join(lines[1:-1]), f'{path}:{step_id}', 'exec')
