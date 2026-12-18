# AeroRc-SkinCraft 1.0.0

삼면도와 횡단면에서 읽은 치수를 바탕으로 **RC 고정익 항공기의 편집 가능한 외피(Skin)**를 Autodesk Fusion에서 만든다. 최초안의 전체 비례를 확인한 뒤, 기체별 결합 계획으로 닫힌 솔리드를 만들 수 있다. 결과는 Fusion 설계 이력이 있는 F3D와 사선·삼면 이미지다.

[도구와 설명서 ZIP](https://github.com/jylee1011/AeroRc-SkinCraft/raw/main/dist/AeroRc-SkinCraft-1.0.0-docs.1.zip) · [SHA-256](https://github.com/jylee1011/AeroRc-SkinCraft/blob/main/dist/AeroRc-SkinCraft-1.0.0-docs.1.zip.sha256) · [입력 데이터와 생성 논리](SKIN-DESIGN.md) · [텍스트 실행 안내](readme.txt)

## 생성 결과 예시

| Bell X-1 | A-4F Skyhawk |
|---|---|
| ![Bell X-1 동체와 주익, 꼬리날개를 결합한 Fusion 화면](docs/bell.png) | ![A-4F의 측면 흡입구와 삼각익을 포함한 Fusion 화면](docs/a4f.png) |
| [동체 단면 12개](examples/bell.json) · 최초안 14개 바디 · Rail 연결 36쌍 | [동체 단면 16개](examples/a4f.json) · 최초안 20개 바디 · Rail 연결 48쌍 |
| [폐쇄 계획](examples/bell-close.json) 적용 후 솔리드 1개, 39면 | [폐쇄 계획](examples/a4f-close.json) 적용 후 솔리드 1개, 50면 |

두 이미지는 1.0.0 정식판의 실제 Fusion 폐쇄 결과다. 두 예제 모두 저장 후 다시 열었을 때 열린 에지가 0개였다. 면 수는 이 예제의 관측값이다. 기체가 달라지면 같은 수치를 목표로 삼지 않는다.

## 어떤 자료가 필요한가

- **동봉 예제 재현**에는 별도의 원도가 필요 없다. `bell`, `a4f`, `f104`, `f4u`, `mig15`의 설계 입력이 들어 있다.
- **새 기체 설계**에는 축척을 정할 기준 치수, 기수부터 꼬리까지의 상·하 윤곽과 반폭, 주요 위치의 횡단면, 날개와 미익의 앞전·뒷전·높이·두께, 캐노피와 흡입구 등 기종별 특징이 필요하다. 삼면도·단면도·메시에서 설계자가 읽은 값을 mm 단위의 `design/layout.json`으로 정리한다. 사진이나 메시만 넣어 자동 변환하는 기능은 없다.
- **솔리드 폐쇄**에는 바디 이름과 결합 순서를 담은 `design/close.json`이 추가로 필요하다. 실제 입력 구조는 [설계 명세와 예제](SKIN-DESIGN.md)를 참고한다.

## 외피를 설계하는 기준

1. **전체 윤곽과 배치를 먼저 맞춘다.** 기수, 최대폭, 익근, 동체가 좁아지는 위치와 꼬리 등 형상이 바뀌는 지점에 단면을 둔다. 기준점과 축척을 고정하고 서로 다른 방향의 실루엣을 따로 판단한다.
2. **직선과 곡선을 구분한다.** 날개 앞전·뒷전의 직선 테이퍼를 보존하고 굽힘과 둥근 끝은 구간을 나눈다. 동체는 상·하·측면 Rail로 단면 사이의 곡률을 제어한다.
3. **특징을 유지한 채 제어점을 줄인다.** 필요한 특징점을 보호하고 대응점이 명확한 구간에서 단면과 Rail을 연동한다. 익면과 캐노피, 흡입구는 역할별 바디로 구성한다.
4. **검토와 폐쇄를 분리한다.** 최초안은 원도 대조에 사용한다. 폐쇄할 때 기존 면과 교차 경계를 우선 사용하고 노출된 빈 구간만 보완한다. 내부 덕트·구조 설계나 비행 적합성은 다루지 않는다.

## Bell X-1을 처음부터 재현하기

Windows PowerShell에서 압축을 푼 도구 폴더 또는 복제한 저장소 루트를 연다. Python 3.12와 동봉 requirements.txt를 사용한다. Fusion과 로컬 MCP 서버는 별도 준비가 필요하다. Fusion에서 다른 작업을 저장한 뒤 실행한다. 서버는 `http://127.0.0.1:27182/mcp`에서 `fusion_mcp_execute`를 제공해야 한다. 신뢰하는 서버와 입력만 사용한다.

### 1. 설치와 입력 검사

아래 블록은 같은 PowerShell 창에서 순서대로 실행한다. 명령이 실패하면 다음 단계로 넘어가지 않는다. 매번 새로운 프로젝트 경로를 쓴다. A-4F를 재현할 때는 첫 줄의 `bell`을 `a4f`로 바꾸고 처음부터 실행한다.

~~~powershell
$model = 'bell'
$project = "../fleet/$model-$(Get-Date -Format yyyyMMdd-HHmmss)"
python --version
python -m pip install -r requirements.txt
python -B aircraft.py doctor
python -B aircraft.py init $project --example $model
python -B aircraft.py validate $project
~~~

여기까지는 Fusion 없이 가능하다. doctor는 배포 파일과 예제 5개를 확인한다. validate는 입력과 필수 바디 목록을 검사한다. 예제 자체를 바꾸지 말고 새 프로젝트의 `design/layout.json`을 편집한다.

### 2. Fusion에서 최초안 생성

~~~powershell
python -B bridge.py tools
if ($LASTEXITCODE) { throw 'Check the local Fusion MCP server' }
python -B aircraft.py preview $project
if ($LASTEXITCODE) { throw 'Check the preview execution.log' }
python -B aircraft.py list $project
$preview = (Get-ChildItem "$project/runs" -Directory -Filter '*-preview-*' | Sort-Object Name | Select-Object -Last 1).Name
python -B aircraft.py verify $project $preview
Get-ChildItem "$project/runs/$preview/cad" -Filter *.png
~~~

`cad`의 view.png, plan.png, side.png, front.png를 원도와 대조한다. layout.f3d는 편집 가능한 최초안이다. 열린 면이나 별도 바디가 있을 수 있다. `checked`는 기록 검사 결과다. 외형 채택은 검토자가 결정한다. 서버 연결이 실패하면 Fusion과 MCP 서버 실행 여부, 주소와 로컬 접근 권한을 확인한다.

### 3. 채택한 최초안의 사본을 닫고 전달하기

동봉된 폐쇄 계획은 Bell X-1과 A-4F에만 있다. 아래는 방금 확인한 최초안에 적용한다. 다른 실행을 채택했다면 list에서 해당 ID를 찾아 $preview에 지정한다.

~~~powershell
python -B aircraft.py close $project $preview
if ($LASTEXITCODE) { throw 'Check the close execution.log' }
$closed = (Get-ChildItem "$project/runs" -Directory -Filter '*-close-*' | Sort-Object Name | Select-Object -Last 1).Name
python -B aircraft.py verify $project $closed
if ($LASTEXITCODE) { throw 'Check the saved run' }
python -B aircraft.py export $project $closed
python -B verify_delivery.py "$project/exports/$closed.zip"
Get-Content "$project/runs/$closed/cad/results.json"
~~~

성공하면 `5 hashes OK closed`가 표시된다. ZIP을 새 폴더에 풀고 Fusion의 파일 열기에서 컴퓨터의 `layout.f3d`를 선택한다. 바디와 타임라인을 확인한다. verify와 verify_delivery는 파일을 대조하며 Fusion을 실행하지 않는다. 재실행하려면 프로젝트 전체와 도구를 보관한다. 실패 기록은 runs 아래에 남긴다.

[입력 데이터와 생성 논리](SKIN-DESIGN.md) · [간단 입력표](DESIGN-INPUT.md) · [복사·복구와 인계](HANDOFF.md) · [변경 기록](CHANGELOG.md)
