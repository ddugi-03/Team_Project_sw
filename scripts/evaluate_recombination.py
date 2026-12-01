"""Record actual before/after outputs and scores; do not auto-label semantic success."""
import argparse
import json
from pathlib import Path
import time
from urllib.request import Request, urlopen
from datetime import datetime, timezone


def post(base, endpoint, body):
    request = Request(base.rstrip('/') + '/api/v1/' + endpoint,
                      data=json.dumps(body).encode(), headers={'Content-Type':'application/json'}, method='POST')
    with urlopen(request, timeout=240) as response:
        return json.load(response)


def evaluate(case, base):
    parents = case['selected_ideas']
    started = time.monotonic()
    before = post(base, 'combine', dict(selected_ideas=parents, count=1))['ideas'][0]
    before_seconds = time.monotonic() - started
    started = time.monotonic()
    after = post(base, 'combine', dict(selected_ideas=parents, count=1,
                 direction='모든 원본의 핵심 작동 방식을 함께 반영하세요.', required_elements=case['required_elements']))['ideas'][0]
    after_seconds = time.monotonic() - started
    reference = case['reference']
    def score(idea):
        body = post(base, 'similarity', dict(target=idea, candidates=[reference], threshold=.65, top_k=1))
        return dict(status=body['status'], score=body['matches'][0]['score'] if body.get('matches') else None)
    return dict(name=case['name'], before=before, after=after,
                before_seconds=before_seconds, after_seconds=after_seconds,
                before_vs_reference=score(before), after_vs_reference=score(after),
                human_review=dict(both_sources_reflected=None, useful=None, note=''))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases', type=Path, default=Path(__file__).resolve().parents[1]/'docs/evaluation/recombination_cases.json')
    parser.add_argument('--url', default='http://127.0.0.1:8080')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--model-label', required=True, help='Actual generation model/mode used by the running server')
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text(encoding='utf-8'))
    report = dict(created_at=datetime.now(timezone.utc).isoformat(), model_label=args.model_label,
                  note='New paired generations, not a reproduction of the original ten-pair experiment. Repeat runs and human scoring are needed.', results=[])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    for case in cases:
        try:
            report['results'].append(evaluate(case, args.url))
        except Exception as exc:
            report['results'].append(dict(name=case['name'], failed=True, error_type=type(exc).__name__))
            args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
            raise
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(args.out)


if __name__ == '__main__':
    main()
