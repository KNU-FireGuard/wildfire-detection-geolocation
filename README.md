# FireGuard AI

고속도로 CCTV 영상에서 불·연기를 탐지하고, 영상의 산 능선과 지형 데이터를 이용해 추정 화점의 위경도를 계산하는 산불 감지·관제 시스템입니다. 관제 화면에서 실시간 영상, 추정 화점과 오차 범위, 탐지 이력을 확인할 수 있습니다.

## 프로젝트 결과물

- [시연 영상](https://www.youtube.com/watch?v=vGABZcVykUE)
- UCWIT 학술대회 채택 — [「산불 발화 위치 추정을 위한 고속도로 CCTV의 능선 정합 자세 추정과 화각 보정」](docs/papers/FireGuard_UCWIT_publication.docx)

## 회의 내용

- [멘토링 내역](docs/meetings/mentor-meetings-2026.docx)

## 기술 스택

| Category | Technologies & Methods |
| --- | --- |
| Frontend | Vue 3, Vite |
| Backend | Node.js, Express |
| Database | PostgreSQL |
| AI Detection | Python, YOLO26s, OpenCV |
| Geolocation Algorithms | Skyline Matching, DEM-based Ray Casting |
| External Integrations | ITS CCTV API, NAVER Maps API, SOLAPI SMS API |
| Deployment | Docker Compose, Nginx, Tailscale |

## 로컬 실행

이 절의 명령은 저장소 루트 기준입니다.

- Node.js `^20.19.0 || >=22.12.0`, npm, Docker Compose

### 1. 환경변수

#### macOS·Linux / Git Bash

```bash
test -f .env || cp .env.example .env
```

#### Windows CMD

```cmd
if not exist ".env" copy ".env.example" ".env"
```

- `DB_PASSWORD`를 입력하고, `JWT_SECRET`과 `AI_CALLBACK_TOKEN`을 각각 32바이트 이상의 임의 문자열로 설정
- 로컬 문자 테스트는 `SMS_PROVIDER=console`로 설정(로그만 기록)

### 2. 데이터베이스

```bash
docker compose up -d db
```

기존 DB 볼륨은 `sql/init.sql`을 재적용해 스키마를 갱신합니다. `sql/seed.dev.sql`은 테스트 영상 데이터 등록에 사용합니다.

#### macOS·Linux / Git Bash

```bash
docker compose exec -T db sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < sql/init.sql
```

#### Windows CMD

```cmd
docker compose exec -T db sh -c "psql -v ON_ERROR_STOP=1 -U $POSTGRES_USER -d $POSTGRES_DB" < sql\init.sql
```

### 3. 백엔드

```bash
cd backend
npm ci
npm run dev
```

- 상태 확인: `http://127.0.0.1:3000/api/health`

### 4. 프런트엔드

- 백엔드를 실행한 상태에서 새 터미널을 열고 저장소 루트에서 실행
- 지도를 사용하려면 `frontend/.env.local`에 `VITE_NAVER_MAP_CLIENT_ID`를 설정하고 네이버 클라우드 Maps에 Web 서비스 URL 등록(포트 제외, 예: `http://127.0.0.1`)

#### macOS·Linux / Git Bash

```bash
test -f frontend/.env.local || cp frontend/.env.example frontend/.env.local
```

#### Windows CMD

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

### 종료

- 백엔드와 프런트엔드 터미널에서 `Ctrl + C`
- 프로젝트 루트에서 `docker compose down` 실행 시 DB 볼륨 유지

## 기능별 설정

### AI 분석 준비

- Python 3.11과 pip 권장
- [Git LFS](https://git-lfs.com) 설치 후 `git lfs install` 및 `git lfs pull` 실행

- AI 모델은 기본값 `ai/weights/yolo26s_final/weights/best.pt`를 사용, 다른 가중치를 쓰려면 `.env`에 `AI_MODEL_PATH`(저장소 루트 기준 경로) 설정

#### macOS·Linux / Git Bash

```bash
python3 --version
python3 -m pip install -r ai/requirements.txt
```

#### Windows CMD

```cmd
python --version
python -m pip install -r ai/requirements.txt
```

- 가상환경을 쓰는 경우 루트 `.env`의 `PYTHON_EXECUTABLE`에 패키지를 설치한 Python의 절대 경로를 지정하고 백엔드 재시작
- 경로 확인: macOS·Linux는 `python3 -c "import sys; print(sys.executable)"`, Windows는 `python -c "import sys; print(sys.executable)"`

### 테스트 영상 데모

- [AI 분석 준비](#ai-분석-준비)를 마친 뒤, 팀에서 공유받은 테스트 영상을 아래 파일명으로 `data/videos/`에 배치

| 카메라 | 파일명 |
| --- | --- |
| 경북의성 | `경북의성.mp4` |
| 청성 | `청성.mp4` |
| 기도4교 | `기도4교.mp4` |
| 단촌4터널 | `단촌4터널.mp4` |

아래 시드 명령은 로컬 데모 DB에서만 실행

#### macOS·Linux / Git Bash

```bash
docker compose exec -T db sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < sql/seed.dev.sql
```

#### Windows CMD

```cmd
docker compose exec -T db sh -c "psql -v ON_ERROR_STOP=1 -U $POSTGRES_USER -d $POSTGRES_DB" < sql\seed.dev.sql
```

관제 화면에서 테스트 카메라를 선택하고 **Test 분석 시작**을 누르면 원본 영상과 탐지 캡처를 확인할 수 있습니다.

### 실시간 ITS CCTV

- 루트 `.env`에 `ITS_CCTV_API_KEY`를 설정하고 백엔드 재시작
- 관제 화면에서 **CCTV 주소 갱신**
- 실시간 AI 탐지는 [AI 분석 준비](#ai-분석-준비) 후 관리자 설정에서 켜기·끄기 가능(백엔드 시작 시 꺼짐)

### 관리자 계정 및 문자 알림

- 실시간 탐지 제어와 문자 설정이 필요하면 루트 `.env`에 `ADMIN_USERNAME`과 `ADMIN_INITIAL_PASSWORD`(12자 이상)를 설정하고 `backend/`에서 `npm run create-admin`을 최초 한 번 실행
- 계정 생성 후 `.env`에서 `ADMIN_INITIAL_PASSWORD` 값 제거
- 실제 문자 발송은 `SMS_PROVIDER=solapi`, `SOLAPI_API_KEY`, `SOLAPI_API_SECRET`, `SOLAPI_SENDER`를 설정하고 백엔드를 재시작한 뒤 관리자 설정에서 카메라별 수신 번호 등록

## 기술 문서

- [회사 서버 배포](deploy/README.md) · [위치 추정 설계](docs/RayCasting_DEM_Architecture.md)
- [API 명세](docs/API_SPEC.md) · [DB와 ERD](docs/DATABASE.md) · [시스템 아키텍처](docs/System_architecture.md) · [ADR](docs/ADR.md)

## 팀원별 담당

| 팀원 | 담당 |
| --- | --- |
| 김경민 | AI Model Training |
| 김형규 | Geolocation Algorithm Development |
| 유선우 | Backend Development · Server Deployment |
| 채정인 | Frontend Development |
