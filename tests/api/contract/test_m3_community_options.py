"""GET /api/m3/community-options：只读标准社区目录契约。"""
from persistence_python.permissions import Principal
from test_m3_caregivers import m3, AUTH

EXPECTED = ["阳光社区", "幸福社区", "康宁社区", "春晖社区", "怡康社区"]


def test_success_uses_readonly_catalog(m3):
    response = m3.client.get('/api/m3/community-options', headers=AUTH)
    assert response.status_code == 200
    assert response.json() == {
        'code': 'SUCCESS', 'message': '成功', 'data': {'communities': EXPECTED}}
    # 目录不得从护工/机构列表反推：任何 M3 repository 读取都不应发生。
    m3.repo.page.assert_not_called()
    m3.repo.get.assert_not_called()
    m3.repo.dao.assert_not_called()
    assert m3.sent == [(200, ['open', 'resolve', 'commit', 'close'])]


def test_catalog_is_copy(m3):
    first = m3.client.get('/api/m3/community-options', headers=AUTH).json()['data']['communities']
    first.append('伪造社区')
    second = m3.client.get('/api/m3/community-options', headers=AUTH).json()['data']['communities']
    assert second == EXPECTED


def test_unauthenticated(m3):
    response = m3.client.get('/api/m3/community-options')
    assert response.status_code == 401
    assert response.json()['code'] == 'AUTHENTICATION_REQUIRED'
    m3.repo.page.assert_not_called()


def test_denied_for_role_without_caregiver_read(m3):
    m3.sessions.actor = Principal(2, 'elder', 'ELDER', elder_id=1)
    response = m3.client.get('/api/m3/community-options', headers=AUTH)
    assert response.status_code == 403
    assert response.json()['code'] == 'ACCESS_DENIED'
    assert m3.db.events[-2:] == ['rollback', 'close']
    m3.repo.page.assert_not_called()
