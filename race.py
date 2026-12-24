"""Small, sequential task runner for Ollama. Python 3.10+."""
import argparse
import http.client
import json
from pathlib import Path
import statistics
import time

DEFAULT = Path(__file__).with_name('tasks.json')
# Synthetic examples exercise both success and failure paths without a model.
DEMO = {
    'demo-a': ['14', '{"count":3,"city":"Torino"}', 'Team review in Lisbon.'],
    'demo-b': ['14 euros', '{"city":"Torino","count":"3"}', 'Lisbon review on 12 May.'],
}


def validate(tasks):
    if not isinstance(tasks, list) or not tasks:
        raise ValueError('Provide a nonempty JSON array')
    seen = set()
    for task in tasks:
        if not isinstance(task, dict) or not all(
            isinstance(task.get(k), str) and task[k].strip() for k in ('id', 'prompt')
        ):
            raise ValueError('Each task needs a nonempty id and prompt')
        if task['id'] in seen:
            raise ValueError('Duplicate task id')
        seen.add(task['id'])
        fields = set(task) - {'id', 'prompt'}
        if len(fields) != 1 or not fields <= {'exact', 'contains', 'json'}:
            raise ValueError('Use one check: exact, contains or json')
        if 'exact' in task and not isinstance(task['exact'], str):
            raise ValueError('exact must be a string')
        if 'contains' in task:
            words = task['contains']
            if not isinstance(words, list) or not words or not all(
                isinstance(w, str) and w.strip() for w in words
            ):
                raise ValueError('contains needs a nonempty list of strings')
    return tasks


def matches(task, answer):
    if 'exact' in task:
        return answer.strip() == task['exact']
    if 'contains' in task:
        return all(w.casefold() in answer.casefold() for w in task['contains'])
    try:
        actual = json.loads(answer)
        return json.dumps(actual, sort_keys=True, allow_nan=False) == json.dumps(
            task['json'], sort_keys=True, allow_nan=False)
    except (ValueError, RecursionError):
        return False


def generate(model, prompt, port=11434):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=180)
    payload = {'model': model, 'prompt': prompt, 'stream': False,
               'options': {'temperature': 0, 'seed': 42, 'num_predict': 512}}
    started = time.perf_counter()
    try:
        conn.request('POST', '/api/generate', json.dumps(payload).encode(),
                     {'Content-Type': 'application/json'})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f'HTTP {response.status}: check ollama list')
        data = json.loads(response.read(4_000_000))
    finally:
        conn.close()
    elapsed = round(time.perf_counter() - started, 3)
    if not isinstance(data, dict) or data.get('done') is not True or not isinstance(data.get('response'), str):
        raise ValueError('Incomplete Ollama response')
    count, duration = data.get('eval_count'), data.get('eval_duration')
    rate = None
    if isinstance(count, int) and isinstance(duration, int) and duration > 0:
        rate = round(count * 1_000_000_000 / duration, 2)
    return data['response'], elapsed, rate


def run(models, tasks, demo=False, answers=False):
    rows = []
    for model in models:
        for i, task in enumerate(tasks):
            row = {'model': model, 'task': task['id']}
            try:
                if demo:
                    answer, seconds, rate = DEMO[model][i], None, None
                else:
                    answer, seconds, rate = generate(model, task['prompt'])
                row.update(passed=matches(task, answer), seconds=seconds, tokens_per_second=rate)
                if answers:
                    row['answer'] = answer
            except (OSError, ValueError, http.client.HTTPException) as exc:
                row.update(passed=False, error=str(exc))
            rows.append(row)
    return rows


def median(rows, key):
    values = [r[key] for r in rows if r.get(key) is not None]
    return f'{statistics.median(values):.2f}' if values else '-'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('models', nargs='*')
    parser.add_argument('--demo', action='store_true')
    parser.add_argument('--tasks', type=Path)
    parser.add_argument('--out', type=Path, help='Create a new JSON report')
    parser.add_argument('--answers', action='store_true', help='Include model output in report')
    parser.add_argument('--fail-on-miss', action='store_true', help='Return exit code 1 for wrong answers')
    args = parser.parse_args()
    if args.demo and (args.models or args.tasks):
        parser.error('Demo uses only bundled tasks and synthetic models')
    if not args.demo and not args.models:
        parser.error('Give model names or use --demo')
    if args.answers and not args.out:
        parser.error('--answers requires --out')
    models = list(DEMO) if args.demo else list(dict.fromkeys(args.models))
    try:
        tasks = validate(json.loads((args.tasks or DEFAULT).read_text(encoding='utf-8')))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    rows = run(models, tasks, args.demo, args.answers)
    if args.demo:
        print('DEMO | Synthetic answers, no timing measurements')
    print('MODEL                     PASS   MEDIAN S   GEN TOK/S   MISSED TASKS')
    for model in models:
        group = [r for r in rows if r['model'] == model]
        misses = [ascii(r['task']) for r in group if not r['passed']]
        score = f'{len(group)-len(misses)}/{len(group)}'
        print(f'{ascii(model):24} {score:>5} {median(group,"seconds"):>10} '
              f'{median(group,"tokens_per_second"):>11}   {", ".join(misses) or "-"}')
        for error in sorted({r['error'] for r in group if 'error' in r}):
            print('  Error:', ascii(error))
    if args.out:
        try:
            with args.out.open('x', encoding='utf-8') as file:
                json.dump({'demo': args.demo, 'results': rows}, file, indent=2)
        except OSError as exc:
            parser.error(str(exc))
    if any('error' in r for r in rows):
        return 2
    if args.fail_on_miss and any(not r['passed'] for r in rows):
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
