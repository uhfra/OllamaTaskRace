# OllamaTaskRace

Which model can actually follow your instructions on your computer? Run the same tasks sequentially, inspect failures and compare generation speed. **Python 3.10+ · no pip install · no judge model.**

[Open the interactive demo](https://uhfra.github.io/OllamaTaskRace/) · [Browse beginner issues](https://github.com/uhfra/OllamaTaskRace/contribute)

## Try it without Ollama

Download or clone this repository. In its directory run:

```sh
python3 race.py --demo
```

```text
DEMO | Synthetic answers, no timing measurements
MODEL                     PASS   MEDIAN S   GEN TOK/S   MISSED TASKS
'demo-a'                   2/3          -           -   'summary'
'demo-b'                   1/3          -           -   'total', 'extract-it'
```

The demo uses fixed answers. For instance, returning "14 euros" fails a request for a number alone. No model is downloaded and no timing is invented.

## Compare installed models

Start [Ollama](https://ollama.com/) and use two names from `ollama list` in place of these examples:

```sh
python3 race.py llama3.2:1b qwen2.5:3b --out results.json
```

The runner calls [POST /api/generate](https://docs.ollama.com/api/generate) at 127.0.0.1:11434. Choose locally installed models if the input must stay offline. Your Ollama server can route cloud models remotely. Only run prompts you trust. Output is never executed. Reports omit prompts and answers by default. Add `--answers` to include raw responses. Existing files are never overwritten.

## Add a task in JSON

Save this as my-tasks.json and pass `--tasks my-tasks.json` alongside model names:

```json
[
  {"id":"city","prompt":"Return only the capital of Italy in English.","exact":"Rome"},
  {"id":"tags","prompt":"Name the two poles of Earth.","contains":["north","south"]},
  {"id":"count","prompt":"Return only JSON with key n and numeric value 2.","json":{"n":2}}
]
```

Use a unique id and exactly one check. Exact trims surrounding answer whitespace. Contains checks all substrings ignoring case. JSON ignores object key order but preserves types, array order and differences such as 2 vs 2.0. Extra prose or Markdown fences fail JSON checks.

Try the synthetic multilingual [date extraction task pack](examples/dates.json) with your installed models:

```sh
python3 race.py llama3.2:1b qwen2.5:3b --tasks examples/dates.json
```

It checks ISO dates extracted from Spanish, German and French sentences.

## Inspect a report

Open the [viewer](https://uhfra.github.io/OllamaTaskRace/) or open `docs/index.html` offline. Select the JSON file produced by `--out` and filter for misses and errors. The file stays in your browser. To inspect individual responses, generate a fresh report with `--answers`. Keep that file private.

```sh
python3 race.py --demo --answers --out example.json
```

## Reading results

- PASS measures these checks only. Substring hits can be misleading. Review actual answers before choosing a model.
- MEDIAN S includes request and model loading. GEN TOK/S uses eval_count divided by eval_duration in seconds, excluding prompt processing. Missing measurements show a dash. Medians include wrong answers but exclude failed requests.
- Each task runs once, in file order, with temperature 0, seed 42 and a 512-token generation cap. Model caching, hardware, tokenizer and reasoning tokens affect results. Repeat with the order reversed before drawing conclusions.
- Exit 0 means the run completed without errors (wrong answers are allowed by default). Use `--fail-on-miss` to return 1 if any answer fails its check, for example `python3 race.py --demo --fail-on-miss` in CI. Invalid input, failed requests or report errors still return 2, even if there are also wrong answers.

## Contribute

Run `node --test viewer.test.mjs` with Node 22 for the viewer. For the Python runner, run `python3 -m unittest -v`. The tests use a mock HTTP server. No GPU is required. Try a short task in your language with an invented input and one right and wrong example. Keep the demo fixtures in sync if you edit tasks.json. Never submit private prompts or personal reports.

Built with Codex assistance. [MIT license](LICENSE).
