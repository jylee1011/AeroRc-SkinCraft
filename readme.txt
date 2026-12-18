AeroRc-SkinCraft 1.0.0  |  RC 고정익 외피 재현 안내

동봉 예제는 추가 도면 없이 실행할 수 있다. 새 기체를 설계할 때는
SKIN-DESIGN.md의 좌표 기준과 입력 항목을 먼저 읽는다.
README.md에 Bell X-1과 A-4F의 실제 Fusion 결과가 있다.

Bell X-1을 처음부터 재현하기

Windows PowerShell에서 압축을 푼 도구 폴더 또는 복제한 저장소 루트를 연다. Python 3.12와 동봉 requirements.txt를 사용한다. Fusion과 로컬 MCP 서버는 별도 준비가 필요하다. Fusion에서 다른 작업을 저장한 뒤 실행한다. 서버는 http://127.0.0.1:27182/mcp에서 fusion_mcp_execute를 제공해야 한다. 신뢰하는 서버와 입력만 사용한다.

1. 설치와 입력 검사

아래 블록은 같은 PowerShell 창에서 순서대로 실행한다. 명령이 실패하면 다음 단계로 넘어가지 않는다. 매번 새로운 프로젝트 경로를 쓴다. A-4F를 재현할 때는 첫 줄의 bell을 a4f로 바꾸고 처음부터 실행한다.

$model = 'bell'
$project = "../fleet/$model-$(Get-Date -Format yyyyMMdd-HHmmss)"
python --version
python -m pip install -r requirements.txt
python -B aircraft.py doctor
python -B aircraft.py init $project --example $model
python -B aircraft.py validate $project

여기까지는 Fusion 없이 가능하다. doctor는 배포 파일과 예제 5개를 확인한다. validate는 입력과 필수 바디 목록을 검사한다. 예제 자체를 바꾸지 말고 새 프로젝트의 design/layout.json을 편집한다.

2. Fusion에서 최초안 생성

python -B bridge.py tools
if ($LASTEXITCODE) { throw 'Check the local Fusion MCP server' }
python -B aircraft.py preview $project
if ($LASTEXITCODE) { throw 'Check the preview execution.log' }
python -B aircraft.py list $project
$preview = (Get-ChildItem "$project/runs" -Directory -Filter '*-preview-*' | Sort-Object Name | Select-Object -Last 1).Name
python -B aircraft.py verify $project $preview
Get-ChildItem "$project/runs/$preview/cad" -Filter *.png

cad의 view.png, plan.png, side.png, front.png를 원도와 대조한다. layout.f3d는 편집 가능한 최초안이다. 열린 면이나 별도 바디가 있을 수 있다. checked는 기록 검사 결과다. 외형 채택은 검토자가 결정한다. 서버 연결이 실패하면 Fusion과 MCP 서버 실행 여부, 주소와 로컬 접근 권한을 확인한다.

3. 채택한 최초안의 사본을 닫고 전달하기

동봉된 폐쇄 계획은 Bell X-1과 A-4F에만 있다. 아래는 방금 확인한 최초안에 적용한다. 다른 실행을 채택했다면 list에서 해당 ID를 찾아 $preview에 지정한다.

python -B aircraft.py close $project $preview
if ($LASTEXITCODE) { throw 'Check the close execution.log' }
$closed = (Get-ChildItem "$project/runs" -Directory -Filter '*-close-*' | Sort-Object Name | Select-Object -Last 1).Name
python -B aircraft.py verify $project $closed
if ($LASTEXITCODE) { throw 'Check the saved run' }
python -B aircraft.py export $project $closed
python -B verify_delivery.py "$project/exports/$closed.zip"
Get-Content "$project/runs/$closed/cad/results.json"

성공하면 5 hashes OK closed가 표시된다. ZIP을 새 폴더에 풀고 Fusion의 파일 열기에서 컴퓨터의 layout.f3d를 선택한다. 바디와 타임라인을 확인한다. verify와 verify_delivery는 파일을 대조하며 Fusion을 실행하지 않는다. 재실행하려면 프로젝트 전체와 도구를 보관한다. 실패 기록은 runs 아래에 남긴다.

동봉 입력을 수정하지 않았을 때의 기준
Bell X-1  최초안 14개 바디, Rail 연결 36쌍, 폐쇄 후 단일 솔리드 39면
A-4F      최초안 20개 바디, Rail 연결 48쌍, 폐쇄 후 단일 솔리드 50면

나머지 예제 f104, f4u, mig15는 최초안까지 실행한다.
프로젝트 복사와 오류 진단은 HANDOFF.md를 참고한다.
