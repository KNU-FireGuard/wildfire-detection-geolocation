# FireGuard AI

FireGuard는 고속도로 CCTV 영상에서 산불 의심 징후인 불과 연기를 탐지하고, 영상의 산 능선과 지형 데이터를 바탕으로 추정 화점의 위경도를 계산하는 산불 감지·관제 시스템입니다. 관제 담당자는 대시보드에서 실시간 CCTV 영상과 탐지 이력을 확인하고, 추정 화점과 오차 범위를 지도에서 확인할 수 있습니다.

## 팀원별 담당

| 팀원 | 담당 |
| --- | --- |
| 김경민 | AI Model Training |
| 김형규 | Geolocation Algorithm Development |
| 유선우 | Backend Development · Server Deployment |
| 채정인 | Frontend Development |

## 실행 안내

- 모든 명령은 별도 안내가 없으면 프로젝트 루트에서 실행
- Bash는 macOS·Linux·Git Bash용, Windows 명령은 CMD용
- 실제 영상 4개는 Git에 없으므로 조장에게 요청
- 아래 실행 절차는 로컬 개발·테스트 영상 데모용, 회사 서버는 [배포 안내](deploy/README.md)를 따르며 `sql/seed.dev.sql`을 전달·실행하지 않음

## 준비물

- 회사 서버 배포와 개인 Mac 데모 분리 절차: [배포 안내](deploy/README.md)
- 회사 서버 배포에는 테스트 영상·테스트 메타데이터 seed를 전달하지 않으며 배포 준비 파일은 실행 전 검증 필요

- Node.js `^20.19.0 || >=22.12.0`과 npm
- Python 3.11과 pip 권장, `pip install`은 패키지만 설치하며 Python 버전은 변경하지 않음
- Docker와 Docker Compose
- [Git LFS](https://git-lfs.com): 저장소를 내려받기 전에 `git lfs install` 실행, 설치하지 않으면 모델 가중치(`.pt`)가 포인터 파일로 받아져 분석이 실패

## 1 환경 파일과 DB

- `.env`가 없으면 예시 파일을 복사

### Bash

```bash
test -f .env || cp .env.example .env
```

### Windows CMD

```cmd
if not exist ".env" copy ".env.example" ".env"
```

- `.env`의 `DB_PASSWORD`, `ADMIN_USERNAME`, `ADMIN_INITIAL_PASSWORD`, `JWT_SECRET`, `AI_CALLBACK_TOKEN` 입력
- `JWT_SECRET`은 32바이트 이상의 임의 문자열로 설정
- `AI_CALLBACK_TOKEN`은 32바이트 이상의 임의 문자열로 설정
- 초기 관리자 비밀번호는 12자 이상으로 설정
- AI 모델은 기본값 `ai/weights/yolo26s_final/weights/best.pt`를 사용, 다른 가중치를 쓰려면 `.env`에 `AI_MODEL_PATH`(저장소 루트 기준 경로) 설정

카메라 Test·실시간 분석에 사용할 Python 버전을 확인한 뒤 같은 실행 파일로 AI 패키지 설치

### Bash

```bash
python3 --version
python3 -m pip install -r ai/requirements.txt
```

### Windows CMD

```cmd
python --version
python -m pip install -r ai/requirements.txt
```

- Backend는 기본적으로 macOS·Linux에서 `python3`, Windows에서 `python` 실행
- 여러 Python이나 가상환경을 사용하면 루트 `.env`의 `PYTHON_EXECUTABLE`에 패키지를 설치한 Python 실행 파일의 절대 경로를 설정한 뒤 Backend 재시작
- 경로 확인: macOS·Linux는 `python3 -c "import sys; print(sys.executable)"`, Windows는 `python -c "import sys; print(sys.executable)"`

```text
docker compose up -d db
```

- 기존 DB 볼륨을 사용하는 경우 아래 명령을 다시 실행해 ITS 카메라·실시간 탐지·이벤트 확인 컬럼과 캡처 테이블 반영, 기존 데이터는 유지

### Bash

```bash
docker compose exec -T db sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < sql/init.sql
```

### Windows CMD

```cmd
docker compose exec -T db sh -c "psql -v ON_ERROR_STOP=1 -U $POSTGRES_USER -d $POSTGRES_DB" < sql\init.sql
```

## 2 영상 등록

- 조장에게 받은 영상을 아래 파일명으로 `data/videos/`에 배치

| 카메라 | 파일명 |
| --- | --- |
| 경북의성 | `경북의성.mp4` |
| 청성 | `청성.mp4` |
| 기도4교 | `기도4교.mp4` |
| 단촌4터널 | `단촌4터널.mp4` |

### Bash

```bash
docker compose exec -T db sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < sql/seed.dev.sql
```

### Windows CMD

```cmd
docker compose exec -T db sh -c "psql -v ON_ERROR_STOP=1 -U $POSTGRES_USER -d $POSTGRES_DB" < sql\seed.dev.sql
```

## 3 관리자 계정과 Backend

- 새 터미널에서 실행
- `npm run create-admin`은 SMS 설정·발송 내역 관리와 실시간 탐지 ON/OFF 사용 시 최초 한 번 실행, 대시보드·Test·이벤트 확인·CCTV 갱신에는 관리자 로그인 불필요
- 생성 후 `.env`의 `ADMIN_INITIAL_PASSWORD` 값 삭제

```text
cd backend
npm ci
npm run create-admin
npm run dev
```

- Backend 주소: `http://127.0.0.1:3000`
- 상태 확인: `http://127.0.0.1:3000/api/health`, Backend의 `/`는 화면 경로가 없어 404 반환, 로컬 화면은 Frontend 실행 후 `http://127.0.0.1:5173` 접속
- ITS 실영상 사용 시 루트 `.env`에 `ITS_CCTV_API_KEY=발급키` 설정 후 Backend 재시작
- 대시보드의 CCTV 주소 갱신 버튼에서 로그인 없이 최초 목록 조회 또는 영상 주소 수동 갱신
- 새 화재·연기는 유형별 팝업으로 표시, 지도에서 보기·확인 완료·나중에 확인 선택, 팝업 닫기와 Esc는 이벤트 확인 상태를 바꾸지 않음
- Test 카메라를 선택한 뒤 `Test 분석 시작`을 누르면 로그인 없이 분석 실행, 화면에는 원본 영상을 재생하고 확정 탐지는 캡처로 기록
- 최초 확정 후 같은 유형의 확정 탐지가 이어지면 영상 시간 기준 5초 간격으로 캡처 추가, 캡처를 선택하면 팝업으로 확대 표시
- 기존 DB는 캡처 기능 사용 전 위 `sql/init.sql` 재적용 절차 실행 후 Backend 재시작, 캡처 테이블만 추가할 때는 `sql/003-event-captures.sql` 사용
- Backend 재시작 시 실시간 AI 분석은 항상 OFF, `관리자 설정`에서 관리자 로그인 후 실시간 탐지 켜기·끄기 선택
- 실시간 탐지를 꺼도 CCTV 영상 재생과 테스트 분석은 유지, 기본 작업자는 `ai/inference/live_runner.py`이며 `AI_LIVE_RUNNER_PATH`는 비워 둬도 됨
- 실시간도 목표 5fps·최근 20프레임 중 16회·불 0.3/연기 0.5 적용, Backend 로그의 실제 추론 `analysis_fps`·결과 유효시간 내 처리 `usable_fps`·`dropped`·`timings`로 속도 확인
- 영상 연결 중·영상 수신 실패·분석 지연을 구분하여 표시, 탐지 결과와 독립된 작업자 상태를 5초 간격으로 수신하므로 느린 추론이나 한 카메라 장애만으로 전체 AI를 재시작하지 않음
- 추론 대기는 1초 이내 프레임만 선택하고 결과는 대기열 등록 후 최대 5초 이내만 사용, 0.4초 간격·순번 누락·약 4초 구간 검사는 유지하므로 CPU가 목표 속도를 못 맞추면 확정 탐지가 발생하지 않을 수 있음
- 실시간 확정 탐지는 위치 계산을 기다리지 않고 먼저 전송, 위치는 계산 후 같은 이벤트에 보완
- 실시간 위치는 고정 자세가 없어도 능선·DEM으로 자동 추정, 화각 미등록 시 기본 60° 사용, Backend 로그의 `location_ready`·`reason`·`warnings`·`retry_in_s`로 준비·실패·재시도 확인
- 화재 문자: 기존 DB는 `sql/init.sql` 재실행, 사이드 메뉴 `관리자 설정`에서 관리자 로그인 후 카메라별 번호 설정과 발송 내역 확인
- `.env.example`은 실제 발송용 `SMS_PROVIDER=solapi`로 설정, 로그만 확인하려면 `console`로 변경
- `SMS_PROVIDER` 미설정 시에는 `console`로 동작하며 실제 발송 없이 Backend 로그와 발송 내역만 기록
- 실제 발송은 [솔라피](https://solapi.com) 가입 후 `.env`에 `SMS_PROVIDER=solapi`, `SOLAPI_API_KEY`, `SOLAPI_API_SECRET`, `SOLAPI_SENDER` 설정, Backend 재시작
- 가입 본인인증 번호는 발신번호로 자동 등록, 가입 시 300P 무료(SMS 건당 18P), 소진되면 충전 필요

## 4 Frontend

- 다른 터미널에서 프로젝트 루트 기준으로 환경 파일 준비
- 지도 사용 시 `frontend/.env.local`에 `VITE_NAVER_MAP_CLIENT_ID` 설정
- 네이버 클라우드 Maps의 Web 서비스 URL에 접속 주소를 포트 없이 등록(`http://localhost`, `http://127.0.0.1`)
- 등록하지 않은 주소로 접속하면 지도 인증이 실패하므로 등록한 주소로 접속

### Bash

```bash
test -f frontend/.env.local || cp frontend/.env.example frontend/.env.local
```

### Windows CMD

```cmd
if not exist "frontend\.env.local" copy "frontend\.env.example" "frontend\.env.local"
```

```text
cd frontend
npm ci
npm run dev
```

- 화면 주소: `http://127.0.0.1:5173`
- Backend 없이 화면 예시만 볼 때 `frontend/.env.local`의 `VITE_DATA_SOURCE=mock`으로 변경 후 Frontend 재시작

## 종료

- Backend와 Frontend 터미널에서 `Ctrl + C`
- 프로젝트 루트에서 `docker compose down`, DB 데이터는 유지

## 문서

- [API 명세](docs/API_SPEC.md) · [DB와 ERD](docs/DATABASE.md) · [시스템 아키텍처](docs/System_architecture.md) · [ADR](docs/ADR.md)
