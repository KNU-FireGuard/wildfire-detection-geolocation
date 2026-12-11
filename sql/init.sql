-- 새 DB의 초기 스키마와 기존 DB의 누락된 테이블을 생성합니다.
-- 기존 테이블은 유지하되 admins의 불필요한 시각 컬럼은 제거합니다.
-- 모든 작업을 하나의 트랜잭션으로 처리합니다.
BEGIN;

CREATE TABLE IF NOT EXISTS cameras (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL CHECK (btrim(name) <> ''),
    source_type TEXT NOT NULL DEFAULT 'test' CHECK (source_type IN ('test', 'live')),
    provider_key TEXT,
    latitude DOUBLE PRECISION CHECK (latitude BETWEEN -90 AND 90),
    longitude DOUBLE PRECISION CHECK (longitude BETWEEN -180 AND 180),
    -- 화재 탐지 문자를 받을 번호, 카메라당 1개이며 NULL이면 발송하지 않습니다.
    alert_phone TEXT CHECK (alert_phone ~ '^010[0-9]{8}$'),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK ((latitude IS NULL) = (longitude IS NULL))
);

-- 기존 DB의 카메라는 개발용 영상으로 등록되었으므로 test로 채웁니다.
ALTER TABLE cameras ADD COLUMN IF NOT EXISTS source_type TEXT NOT NULL DEFAULT 'test'
    CHECK (source_type IN ('test', 'live'));
ALTER TABLE cameras ADD COLUMN IF NOT EXISTS provider_key TEXT;
ALTER TABLE cameras ADD COLUMN IF NOT EXISTS alert_phone TEXT
    CHECK (alert_phone ~ '^010[0-9]{8}$');
CREATE UNIQUE INDEX IF NOT EXISTS cameras_provider_key_idx ON cameras(provider_key);

CREATE TABLE IF NOT EXISTS videos (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- 카메라 정보를 알 수 없는 제공 영상은 NULL을 허용합니다.
    camera_id INTEGER REFERENCES cameras(id),
    original_filename TEXT NOT NULL CHECK (btrim(original_filename) <> ''),
    file_path TEXT NOT NULL CHECK (btrim(file_path) <> ''),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS detection_events (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    video_id INTEGER REFERENCES videos(id),
    camera_id INTEGER REFERENCES cameras(id),
    class TEXT NOT NULL CHECK (btrim(class) <> ''),
    -- 영상 재생 시간이 아니라 프로그램이 탐지한 실제 시각입니다.
    started_at TIMESTAMPTZ NOT NULL,
    -- 진행 중에는 NULL, 종료 시 마지막 탐지 시각을 기록합니다.
    ended_at TIMESTAMPTZ,
    max_confidence DOUBLE PRECISION NOT NULL CHECK (max_confidence BETWEEN 0 AND 1),
    estimated_latitude DOUBLE PRECISION CHECK (estimated_latitude BETWEEN -90 AND 90),
    estimated_longitude DOUBLE PRECISION CHECK (estimated_longitude BETWEEN -180 AND 180),
    error_range_m DOUBLE PRECISION CHECK (error_range_m >= 0 AND error_range_m < 'Infinity'::DOUBLE PRECISION),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    -- 수정 시 Backend의 UPDATE 문에서 CURRENT_TIMESTAMP로 갱신해야 합니다.
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (ended_at IS NULL OR ended_at >= started_at),
    CHECK ((estimated_latitude IS NULL) = (estimated_longitude IS NULL)),
    CHECK (error_range_m IS NULL OR estimated_latitude IS NOT NULL)
);

ALTER TABLE detection_events ALTER COLUMN video_id DROP NOT NULL;
ALTER TABLE detection_events ADD COLUMN IF NOT EXISTS camera_id INTEGER REFERENCES cameras(id);
-- 운영자가 이벤트를 확인한 시각, NULL이면 확인 대기입니다.
ALTER TABLE detection_events ADD COLUMN IF NOT EXISTS acknowledged_at TIMESTAMPTZ;
ALTER TABLE detection_events ADD COLUMN IF NOT EXISTS location_warnings TEXT[] NOT NULL DEFAULT '{}';
DO $$ BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'detection_events_source_check'
          AND conrelid = 'detection_events'::regclass
    ) THEN
        ALTER TABLE detection_events ADD CONSTRAINT detection_events_source_check
            CHECK ((video_id IS NOT NULL) <> (camera_id IS NOT NULL));
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS admins (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username TEXT NOT NULL UNIQUE CHECK (btrim(username) <> ''),
    password_hash TEXT NOT NULL CHECK (btrim(password_hash) <> '')
);

ALTER TABLE admins DROP COLUMN IF EXISTS created_at;
ALTER TABLE admins DROP COLUMN IF EXISTS updated_at;

-- 공용 sms_recipients는 카메라별 번호(cameras.alert_phone)로 대체되어 더 이상 생성하지 않습니다.
-- 기존 DB의 sms_recipients는 삭제하지 않고 그대로 둡니다.

-- 화재 탐지 문자 발송 기록, 번호는 발송 당시 값을 보관합니다.
CREATE TABLE IF NOT EXISTS sms_logs (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    camera_id INTEGER REFERENCES cameras(id),
    event_id INTEGER REFERENCES detection_events(id),
    -- skipped(번호 미설정)는 NULL
    phone_number TEXT,
    message TEXT NOT NULL CHECK (btrim(message) <> ''),
    status TEXT NOT NULL CHECK (status IN ('sent', 'failed', 'skipped')),
    provider TEXT NOT NULL CHECK (btrim(provider) <> ''),
    error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS videos_camera_id_idx ON videos(camera_id);
CREATE INDEX IF NOT EXISTS detection_events_video_id_idx ON detection_events(video_id);
CREATE INDEX IF NOT EXISTS detection_events_camera_id_idx ON detection_events(camera_id);
CREATE INDEX IF NOT EXISTS sms_logs_created_at_idx ON sms_logs(created_at DESC, id DESC);

CREATE TABLE IF NOT EXISTS event_captures (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES detection_events(id) ON DELETE CASCADE,
    video_time_ms BIGINT NOT NULL CHECK (video_time_ms >= 0),
    jpeg BYTEA NOT NULL CHECK (octet_length(jpeg) BETWEEN 4 AND 2097152),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (event_id, video_time_ms)
);

COMMIT;
