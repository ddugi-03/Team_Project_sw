import unittest
from unittest.mock import AsyncMock
from fastapi.testclient import TestClient
from main import create_app
from app.api.v1.endpoints import similarity as api
from app.services.similarity import VectorCache, unit_vector


def card(key, parents=None):
    return dict(id=key, title=key, description='아이디어 설명', parent_ids=parents or ['a','b'])


class SimilarityTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        self.provider = type('Provider', (), {'model':'test', 'namespace':('test',)})()
        self.provider.embed = AsyncMock(return_value=[[1,0],[1,0],[0,1]])
        self.app.dependency_overrides[api.get_embedding_provider] = lambda: self.provider
        api.cache = VectorCache()
        self.payload = dict(target=card('new'), candidates=[card('old'),card('other')], threshold=0.8)

    def test_ranking_flags_and_cache(self):
        result = self.client.post('/api/v1/similarity',json=self.payload)
        self.assertEqual(result.status_code,200,result.text)
        body=result.json()
        self.assertEqual(body['status'],'checked')
        self.assertEqual(body['compared_count'],2)
        self.assertEqual(body['matches'][0],dict(idea_id='old',score=1.0,is_similar=True))
        self.assertFalse(body['matches'][1]['is_similar'])
        self.client.post('/api/v1/similarity',json=self.payload)
        self.assertEqual(self.provider.embed.await_count,1)

    def test_excludes_self_roots_and_direct_parents(self):
        self.payload['candidates']=[card('new'),card('a'),card('root',[])]
        # Explicit root because helper supplies defaults for empty parents.
        self.payload['candidates'][-1]['parent_ids']=[]
        body=self.client.post('/api/v1/similarity',json=self.payload).json()
        self.assertEqual(body['status'],'no_candidates')
        self.provider.embed.assert_not_awaited()

    def test_missing_provider_and_bad_vectors_are_unavailable_not_clear(self):
        for vectors in [None, [], [[1,0],[1]], [[0,0]]*3, [[float('nan'),0]]*3,
                        [[True,0]]*3, [[1,0],[1],[1,0]]]:
            self.provider.embed.return_value=vectors
            body=self.client.post('/api/v1/similarity',json=self.payload).json()
            self.assertEqual(body['status'],'unavailable')
            self.assertEqual(body['matches'],[])
            self.assertEqual(len(api.cache.items),0)
        self.app.dependency_overrides[api.get_embedding_provider]=lambda: None
        self.assertEqual(self.client.post('/api/v1/similarity',json=self.payload).json()['error_code'],
                         'EMBEDDING_NOT_CONFIGURED')

    def test_content_and_model_changes_invalidate_cache(self):
        self.client.post('/api/v1/similarity',json=self.payload)
        self.payload['target']['description']='수정된 설명'
        self.provider.embed.return_value=[[0,1]]
        self.assertEqual(self.client.post('/api/v1/similarity',json=self.payload).json()['status'],'checked')
        self.assertEqual(len(self.provider.embed.call_args.args[0]),1)
        self.provider.namespace=('different-model',)
        self.provider.embed.return_value=[[1,0]]*3
        self.client.post('/api/v1/similarity',json=self.payload)
        self.assertEqual(len(self.provider.embed.call_args.args[0]),3)

    def test_invalid_requests(self):
        for update in [dict(threshold=2),dict(top_k=0),dict(candidates=[card('x'),card('x')]),
                       dict(target={**card('root'),'parent_ids':[]})]:
            response=self.client.post('/api/v1/similarity',json={**self.payload,**update})
            self.assertEqual(response.status_code,422)

    def test_cache_expiry_and_capacity_and_stable_normalization(self):
        cache=VectorCache(capacity=1)
        cache.put('m','a',(1,0));cache.put('m','b',(0,1))
        self.assertIsNone(cache.get('m','a'))
        self.assertEqual(cache.get('m','b'),(0,1))
        cache=VectorCache(ttl=-1);cache.put('m','a',(1,0))
        self.assertIsNone(cache.get('m','a'))
        self.assertAlmostEqual(sum(x*x for x in unit_vector([1e308,1e308])),1)
