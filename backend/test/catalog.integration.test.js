const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const path = require('node:path');

test('PostgreSQL: catalog queries and initial admin insert', {
  skip: process.env.npm_lifecycle_event !== 'test:integration' && process.env.RUN_DB_TESTS !== '1',
}, async () => {
  const pool = require('../src/config/db');
  let client;
  let server;
  try {
    client = await pool.connect();
    // 세션 전용 임시 테이블로 검증하며 기존 테이블과 데이터는 변경하지 않습니다.
    const schema = readFileSync(path.join(__dirname, '../../sql/init.sql'), 'utf8')
      .replaceAll('CREATE TABLE IF NOT EXISTS ', 'CREATE TEMP TABLE ')
      .replace(/COMMIT;\s*$/, '');
    await client.query(schema);

    const { createAdmin } = require('../src/scripts/create-admin');
    assert.equal(await createAdmin(client, 'admin', 'long-local-password'), true);
    assert.equal(await createAdmin(client, 'admin', 'long-local-password'), false);
    const adminRows = await client.query('SELECT username, password_hash FROM admins');
    assert.equal(adminRows.rows.length, 1);
    assert.equal(adminRows.rows[0].username, 'admin');
    assert.match(adminRows.rows[0].password_hash, /^scrypt\$/);

    await client.query(`
      INSERT INTO cameras (name, source_type, latitude, longitude)
      VALUES ('test camera', 'test', 35.1, 128.1), ('live camera', 'live', NULL, NULL);
      INSERT INTO videos (camera_id, original_filename, file_path)
      VALUES (1, 'known.mp4', 'data/videos/known.mp4'),
             (NULL, 'unknown.mp4', 'data/videos/unknown.mp4');
      INSERT INTO detection_events
        (video_id, class, started_at, ended_at, max_confidence,
         estimated_latitude, estimated_longitude, error_range_m)
      VALUES
        (1, 'fire', '2026-10-01T09:00:00+09:00', '2026-10-01T09:01:00+09:00', 0.9, 35.2, 128.2, 50),
        (2, 'smoke', '2026-10-02T09:00:00+09:00', NULL, 0.8, NULL, NULL, NULL),
        (1, 'fire', '2026-10-02T09:00:00+09:00', NULL, 0.95, 35.3, 128.3, 30);
      UPDATE detection_events SET location_warnings = ARRAY['FOV_DEFAULT_USED'] WHERE id = 1;
    `);

    // API SQL도 같은 연결을 사용해 세션 내 임시 테이블만 조회합니다.
    require.cache[require.resolve('../src/config/db')].exports = {
      query: (...args) => client.query(...args),
    };
    const app = require('../src/app');
    server = app.listen(0, '127.0.0.1');
    await new Promise((resolve, reject) => {
      server.once('listening', resolve);
      server.once('error', reject);
    });
    const base = `http://127.0.0.1:${server.address().port}`;
    const get = async (url, status = 200) => {
      const response = await fetch(base + url);
      assert.equal(response.status, status, url);
      return response.json();
    };

    const cameras = await get('/api/cameras');
    assert.deepEqual(cameras.items.map(row => row.id), [1, 2]);
    assert.deepEqual(cameras.items.map(row => row.source_type), ['test', 'live']);
    assert.equal(cameras.items[1].latitude, null);
    const videos = await get('/api/videos');
    assert.deepEqual(videos.items.map(row => row.id), [2, 1]);
    assert.equal(videos.items[0].camera_id, null);
    assert.equal(videos.items[0].original_filename, 'unknown.mp4');
    assert.ok(videos.items.every(row => !Object.hasOwn(row, 'file_path')));

    const events = await get('/api/events');
    assert.deepEqual(events.items.map(row => row.id), [3, 2, 1]);
    assert.equal(events.items[1].camera_id, null);
    assert.equal(events.items[1].estimated_latitude, null);
    assert.equal(events.items[1].ended_at, null);
    assert.equal(events.items[2].started_at, '2026-10-01T00:00:00.000Z');
    assert.equal(events.items[2].max_confidence, 0.9);
    assert.deepEqual(events.items[2].location_warnings, ['FOV_DEFAULT_USED']);
    assert.deepEqual(events.items[1].location_warnings, []);
    const page = await get('/api/events?limit=1&offset=1');
    assert.deepEqual(page, { items: [events.items[1]], limit: 1, offset: 1 });
    const empty = await get('/api/events?offset=3');
    assert.deepEqual(empty.items, []);
    const detail = await get('/api/events/2');
    assert.deepEqual(detail.item, events.items[1]);
    await get('/api/events/999', 404);

    const liveEvent = await client.query(`
      INSERT INTO detection_events (camera_id, class, started_at, max_confidence)
      VALUES (2, 'smoke', CURRENT_TIMESTAMP, 0.7) RETURNING id
    `);
    const liveDetail = await get(`/api/events/${liveEvent.rows[0].id}`);
    assert.equal(liveDetail.item.camera_id, 2);
    assert.equal(liveDetail.item.video_id, null);

    process.env.AI_CALLBACK_TOKEN = 'catalog-integration-ai-token-32-bytes';
    const { createRun } = require('../src/services/run-manager');
    const run = createRun({ cameraId: 2, videoId: null });
    const postDetection = async location => {
      const response = await fetch(base + '/api/detections', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-AI-Token': process.env.AI_CALLBACK_TOKEN },
        body: JSON.stringify({
          run_id: run.id,
          camera_id: 2,
          detection: { class: 'smoke', confidence: 0.9, bbox: { x1: 1, y1: 1, x2: 2, y2: 2 } },
          location_estimation: location,
        }),
      });
      assert.equal(response.status, 202, await response.text());
    };
    const location = { latitude: 35.2, longitude: 128.2, error_range_m: null };
    await postDetection({ ...location, warnings: ['FOV_DEFAULT_USED'] });
    const eventUrl = `/api/events/${run.eventIdsByClass.get('smoke')}`;
    assert.deepEqual((await get(eventUrl)).item.location_warnings, ['FOV_DEFAULT_USED']);
    await postDetection(null);
    assert.deepEqual((await get(eventUrl)).item.location_warnings, ['FOV_DEFAULT_USED']);
    await postDetection(location);
    assert.deepEqual((await get(eventUrl)).item.location_warnings, []);


    await client.query("INSERT INTO cameras (name, source_type) VALUES ('경북의성', 'live')");
    // 이미 등록된 영상 행은 재사용되어야 하며 중복 행이 생기면 안 됨
    const oldDemo = await client.query(`
      WITH camera AS (INSERT INTO cameras (name, source_type) VALUES ('단촌4터널', 'test') RETURNING id)
      INSERT INTO videos (camera_id, original_filename, file_path)
      SELECT id, '단촌4터널.mp4', 'data/videos/단촌4터널.mp4' FROM camera RETURNING id
    `);
    // 다른 파일명으로 이미 영상을 등록한 카메라는 그대로 두고 새 영상 행을 만들지 않아야 함
    await client.query(`
      WITH camera AS (INSERT INTO cameras (name, source_type) VALUES ('기도4교', 'test') RETURNING id)
      INSERT INTO videos (camera_id, original_filename, file_path)
      SELECT id, '기도4교_긴이름.mp4', 'data/videos/기도4교_긴이름.mp4' FROM camera
    `);
    const seed = readFileSync(path.join(__dirname, '../../sql/seed.dev.sql'), 'utf8')
      .replace(/^--[^\n]*\n(?:--[^\n]*\n)*BEGIN;\s*/, '')
      .replace(/COMMIT;\s*$/, '');
    await client.query(seed);
    const seeded = await client.query("SELECT name, source_type FROM cameras WHERE name = '경북의성' ORDER BY id");
    assert.deepEqual(seeded.rows.map(row => row.source_type), ['live', 'test']);
    const demoCameras = await client.query("SELECT COUNT(*)::int AS count FROM cameras WHERE source_type = 'test' AND name IN ('경북의성', '청성', '기도4교', '단촌4터널')");
    assert.equal(demoCameras.rows[0].count, 4);
    // 단촌4터널은 영상(청주외부1) 위치, 이전 값은 약 2.6km 떨어진 청주외부2 좌표
    const danchon = await client.query("SELECT latitude, longitude FROM cameras WHERE source_type = 'test' AND name = '단촌4터널'");
    assert.deepEqual(danchon.rows, [{ latitude: 36.421821, longitude: 128.724045 }]);
    const demoVideos = await client.query(`
      SELECT video.id, video.original_filename, video.file_path FROM videos AS video
      JOIN cameras AS camera ON camera.id = video.camera_id
      WHERE camera.source_type = 'test' AND camera.name IN ('경북의성', '단촌4터널') ORDER BY camera.name
    `);
    assert.deepEqual(demoVideos.rows.map(row => row.file_path), [
      'data/videos/경북의성.mp4',
      'data/videos/단촌4터널.mp4',
    ]);
    assert.equal(demoVideos.rows[1].id, oldDemo.rows[0].id);
    const customVideos = await client.query(`
      SELECT video.file_path FROM videos AS video JOIN cameras AS camera ON camera.id = video.camera_id
      WHERE camera.source_type = 'test' AND camera.name = '기도4교'
    `);
    assert.deepEqual(customVideos.rows, [{ file_path: 'data/videos/기도4교_긴이름.mp4' }]);
    assert.equal(demoVideos.rows[1].original_filename, '단촌4터널.mp4');
  } finally {
    if (server) await new Promise(resolve => server.close(resolve));
    if (client) {
      await client.query('ROLLBACK');
      client.release();
    }
    await pool.end();
  }
});
