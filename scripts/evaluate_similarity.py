"""Recalculate supplied scores, or explicitly re-embed using a recorded input format."""
import argparse
import asyncio
import csv
import json
from pathlib import Path
import sys
from datetime import datetime, timezone


def metrics(rows, threshold):
    counts = dict(tp=0, fp=0, fn=0, tn=0)
    for row in rows:
        positive = row['유형'].startswith('유형1')
        predicted = float(row['유사도 점수']) >= threshold
        counts['tp' if positive and predicted else 'fn' if positive else 'fp' if predicted else 'tn'] += 1
    tp, fp, fn, tn = [counts[key] for key in ['tp','fp','fn','tn']]
    return dict(threshold=threshold, **counts, count=len(rows), accuracy=(tp+tn)/len(rows),
                precision=tp/(tp+fp) if tp+fp else None, recall=tp/(tp+fn) if tp+fn else None)


async def reembed(rows, args):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
    import httpx
    from app.api.v1.endpoints.similarity import OllamaEmbeddings
    from app.services.similarity import VectorCache, compare_vectors
    from app.services.embedding_text import format_embedding_text, EMBEDDING_FORMAT_VERSION
    provider = OllamaEmbeddings(args.model, args.url)
    # Never confuse a raw-text experiment with the production labelled input contract.
    provider.namespace = (*provider.namespace, args.input_format)
    cache = VectorCache()
    def text(value):
        if args.input_format == 'raw':
            return value
        if args.input_format == 'title':
            return format_embedding_text(value, '')
        return format_embedding_text('', value)
    async with httpx.AsyncClient(timeout=5) as client:
        response = await client.get(args.url.rstrip('/') + '/api/tags')
        response.raise_for_status()
        candidates = response.json().get('models', [])
    model = next((item for item in candidates if item.get('name') in {args.model, args.model+':latest'}), None)
    if model is None:
        raise ValueError('Requested embedding model is not installed.')
    for row in rows:
        supplied = row['유사도 점수']
        score = (await compare_vectors([text(row['아이디어 A']), text(row['아이디어 B'])], provider, cache))[0]
        row['제공된 점수'] = supplied
        row['유사도 점수'] = score
        row['점수 차이'] = score - float(supplied)
    return dict(model=args.model, digest=model.get('digest'), input_format=args.input_format,
                production_format_version=EMBEDDING_FORMAT_VERSION,
                note='title/description modes explicitly assign the supplied single sentence to one field; they do not recover unknown original title/description pairs.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--csv', type=Path, default=Path(__file__).resolve().parents[1]/'docs/evaluation/similarity_30.csv')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--reembed', action='store_true')
    parser.add_argument('--input-format', choices=['raw','title','description'])
    parser.add_argument('--model', default='bge-m3')
    parser.add_argument('--url', default='http://127.0.0.1:11434')
    args = parser.parse_args()
    if args.reembed and args.input_format is None:
        parser.error('--reembed requires an explicit --input-format; the original format is unknown.')
    with args.csv.open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        parser.error('Dataset is empty.')
    for row in rows:
        if not row['유형'].startswith(('유형1','유형2','유형3')):
            parser.error('Unknown reference label.')
        score = float(row['유사도 점수'])
        if not -1 <= score <= 1:
            parser.error('Invalid score.')
    metadata = asyncio.run(reembed(rows, args)) if args.reembed else {}
    report = dict(run_kind='reembedded' if args.reembed else 'supplied_scores_only',
        created_at=datetime.now(timezone.utc).isoformat(), dataset=str(args.csv), **metadata,
        metrics=[metrics(rows, value) for value in [.60,.65,.70,.75,.80]], rows=rows,
        generalization_verified=False)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({key:value for key,value in report.items() if key!='rows'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
