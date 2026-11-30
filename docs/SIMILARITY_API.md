# 5주차 백엔드 B: 유사 후보 패널 API

`POST /api/v1/similarity`는 생성·조합 API와 별도로 호출합니다. 보드를 변경하지 않습니다.

입력: `target`은 새 조합 카드, `candidates`는 보드 카드 배열(최대 500개), `threshold`는 AI 파트가 평가해 정한 기준(-1~1, 필수), `top_k`는 1~5(기본 3)입니다.
카드는 기존 파일 스키마 BoardIdea 형식으로 id/title/description/parent_ids 등을 보냅니다. 프론트의 parentIds를 parent_ids로 변환하세요. 루트 카드는 빈 부모 배열입니다.

자기 자신·직접 부모·일반 생성 카드는 비교에서 제외합니다. 결과는 점수 내림차순이며 동점은 ID 순입니다.

```json
{"target_id":"new","status":"checked","model":"설정한 임베딩 모델","threshold":0.8,"compared_count":2,"matches":[{"idea_id":"old","score":0.9,"is_similar":true}]}
```

수치는 예시입니다. 코사인 점수는 중복 확률이나 창의성 점수가 아닙니다. 기본 임계값을 정답처럼 고정하지 않고 AI 1이 한국어 사례로 평가해야 합니다.

- `checked`: 비교 성공. matches 중 is_similar인 후보만 카드 배지로 안내하고 패널에서 기존 카드 내용을 찾아 표시합니다.
- `no_candidates`: 비교할 기존 조합 결과가 없음. 모델을 호출하지 않습니다.
- `unavailable`: 미설정·모델 연결 실패·시간 초과·잘못된 벡터. 검사 실패이며 '유사 후보 없음'으로 표시하면 안 됩니다. 생성 카드는 그대로 유지합니다.
- 잘못된 요청은 422입니다. 응답은 HTTP 200이어도 반드시 status를 확인해야 합니다.

모델 호출은 FastAPI dependency `get_embedding_provider`로 분리했습니다. 백엔드 A는 model, namespace, async embed(texts)를 가진 제공자로 교체할 수 있습니다. embed는 입력 순서대로 벡터 배열을 반환해야 합니다.

현재 연결 어댑터는 Ollama `POST /api/embed`를 사용하며 truncate=false입니다. 환경변수 EMBEDDING_MODEL을 반드시 설정하고 해당 임베딩 모델을 별도로 준비하세요. 생성용 Qwen 모델이 자동 사용되는 것은 아닙니다. EMBEDDING_BASE_URL은 기본 OLLAMA_BASE_URL 또는 http://localhost:11434입니다. 모델 선정·설치와 실제 한국어 품질 검증은 AI 1/백엔드 A와의 연동 작업입니다.

임베딩 입력은 AI 파트의 format_embedding_text를 사용합니다. `제목: {공백 제거 제목}\n설명: {공백 제거 설명}` 형식을 앞 500자로 제한하며 캐시 형식 버전은 title-description-labels-500-v2입니다. 프로세스별 메모리 캐시는 서버 주소·모델명·텍스트 형식·내용 해시를 기준으로 최대 1000개, 1시간 유지합니다. 재시작 시 비워집니다. 모델 내용이 같은 이름 아래 변경되면 서버를 재시작하세요. 파일의 임베딩 값은 입력받지 않고 복원 후 재계산합니다.

프론트는 응답 target_id와 현재 보드를 확인해 이전 보드에 대한 늦은 응답을 적용하지 않아야 합니다. 패널은 matches의 idea_id로 기존 카드를 찾아 새 카드와 비교합니다. 임베딩만으로 유사한 이유를 자동 설명하지 않습니다.

자동 평가는 편향 해결·양쪽 원본 반영·실현 가능성을 보증하지 않습니다. 공개 운영용 인증·호출 제한·요청 바이트 제한·동시 호출 병합은 이 범위에 포함하지 않습니다.

프론트 패널은 bge-m3 설정을 사용하고 0.65를 팀 전달 임시 기준으로 적용합니다. 원본 30쌍 결과표를 받은 뒤 재현을 검증하며, 현재 검증 완료로 표시하지 않습니다. 비교 패널의 새 조건 재조합은 overlap_point와 new_situation(각 최대 2000자)을 /combine으로 전달합니다.

