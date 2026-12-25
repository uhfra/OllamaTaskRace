import io
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

import race


class Tests(unittest.TestCase):
    def setUp(self):
        self.tasks = race.validate(json.loads(race.DEFAULT.read_text(encoding='utf-8')))

    def test_exact(self):
        self.assertTrue(race.matches(self.tasks[0], ' 14\n'))
        self.assertFalse(race.matches(self.tasks[0], '14 euros'))

    def test_multilingual_dates(self):
        path = race.DEFAULT.parent / 'examples' / 'dates.json'
        tasks = race.validate(json.loads(path.read_text(encoding='utf-8')))
        cases = [('date-es', '2031-03-07', '2031-07-03'),
                 ('date-de', '2032-11-19', '19.11.2032'),
                 ('date-fr', '2033-08-04', '2033-04-08')]
        self.assertEqual(len(tasks), len(cases))
        for task, (task_id, good, bad) in zip(tasks, cases):
            with self.subTest(task_id=task_id):
                self.assertEqual(task['id'], task_id)
                self.assertTrue(race.matches(task, good))
                self.assertFalse(race.matches(task, bad))
                self.assertFalse(race.matches(task, 'Date: ' + good))

    def test_json_types(self):
        self.assertFalse(race.matches({'json': 1}, 'true'))
        self.assertTrue(race.matches({'json': {'a': 1, 'b': 2}}, '{"b":2,"a":1}'))
        self.assertFalse(race.matches({'json': {}}, 'bad input'))

    def test_contains(self):
        self.assertTrue(race.matches(self.tasks[2], 'LISBON 12 may'))
        self.assertFalse(race.matches(self.tasks[2], 'Lisbon'))

    def test_invalid(self):
        for bad in ([], self.tasks * 2, [dict(self.tasks[0], contains=[])],
                    [dict(self.tasks[2], contains=[''])]):
            with self.assertRaises(ValueError):
                race.validate(bad)

    def test_demo_offline(self):
        with patch('race.generate', side_effect=AssertionError):
            data = race.run(race.DEMO, self.tasks, demo=True)
        self.assertEqual(sum(r['passed'] for r in data), 3)
        self.assertTrue(all('answer' not in r and r['seconds'] is None for r in data))

    def test_fail_on_miss_demo_exit_codes(self):
        for flags, expected in (([], 0), (['--fail-on-miss'], 1)):
            with self.subTest(flags=flags), tempfile.TemporaryDirectory() as tmp:
                report = Path(tmp) / 'report.json'
                result = subprocess.run(
                    [sys.executable, str(race.DEFAULT.with_name('race.py')),
                     '--demo', '--out', str(report), *flags],
                    capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, expected, result.stderr)
                self.assertEqual(len(json.loads(report.read_text())['results']), 6)
                self.assertIn('DEMO', result.stdout)

    def test_fail_on_miss_all_pass(self):
        with patch('sys.argv', ['race.py', 'model', '--fail-on-miss']), \
                patch('race.generate', side_effect=[(answer, 0.1, 1) for answer in
                      ('14', '{"count":3,"city":"Torino"}', 'Lisbon 12 May')]), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(race.main(), 0)

    def test_fail_on_miss_request_error_takes_precedence(self):
        with patch('sys.argv', ['race.py', 'model', '--fail-on-miss']), \
                patch('race.generate', side_effect=[('wrong', 0.1, 1),
                      OSError('offline'), ('Lisbon 12 May', 0.1, 1)]), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(race.main(), 2)

    def test_fail_on_miss_invalid_arguments_exit_two(self):
        result = subprocess.run(
            [sys.executable, str(race.DEFAULT.with_name('race.py')), '--fail-on-miss'],
            capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 2)
        self.assertIn('Give model names', result.stderr)

    def test_fail_on_miss_report_error_takes_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / 'report.json'
            report.write_text('existing', encoding='utf-8')
            result = subprocess.run(
                [sys.executable, str(race.DEFAULT.with_name('race.py')),
                 '--demo', '--fail-on-miss', '--out', str(report)],
                capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(report.read_text(encoding='utf-8'), 'existing')

    def test_error_isolation(self):
        with patch('race.generate', side_effect=[OSError('offline'), ('14', 1, 2)]):
            rows = race.run(['one', 'two'], self.tasks[:1])
        self.assertIn('error', rows[0])
        self.assertTrue(rows[1]['passed'])

    def test_http(self):
        calls = []

        class Fake(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                calls.append((self.path, body))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"done":true,"response":"14","eval_duration":500000000,"eval_count":10}')

        with HTTPServer(('127.0.0.1', 0), Fake) as server:
            thread = threading.Thread(target=server.handle_request, daemon=True)
            thread.start()
            answer, elapsed, speed = race.generate('test', 'hello', server.server_port)
            thread.join(2)
        self.assertEqual((answer, speed), ('14', 20))
        self.assertGreaterEqual(elapsed, 0)
        self.assertEqual(calls[0][0], '/api/generate')
        self.assertIs(calls[0][1]['stream'], False)
