# AeroRc-SkinCraft 1.0.0 · 프로젝트와 결과물 인계

## 기체 설계를 이어갈 때

도구 폴더와 기체 폴더를 분리한다. 실행이 끝난 뒤 프로젝트 폴더 전체와 해당 버전의 도구 ZIP을 별도 저장 장치에 보관한다. 실행마다 CAD 사본과 원자료의 해시가 남는다. 원자료 파일은 references에 직접 보관한다.

|항목|역할|
|---|---|
|project.json|프로젝트 ID, 시작 예제, 단위|
|DESIGN.md|설계 의도와 채택한 실행 ID|
|references|보관 가능한 원자료와 출처|
|design|편집하는 layout.json과 선택적 close.json|
|runs|성공 및 실패 기록, 최초안과 폐쇄본의 관계, CAD와 로그|
|exports|선택한 결과를 전달하는 ZIP|

PowerShell에서 도구 폴더를 열고 실행한다. 아래 명령은 기존 Bell 프로젝트를 새 경로로 복사해 검사한다. 복원 사본은 기존 ID를 유지한다. 다른 기체를 시작할 때는 init으로 새 ID를 만든다.

~~~powershell
if (Test-Path ../fleet/BellCopy) { throw 'Choose an unused path' }
Copy-Item -LiteralPath ../fleet/Bell -Destination ../fleet/BellCopy -Recurse
python -B aircraft.py validate ../fleet/BellCopy
python -B aircraft.py list ../fleet/BellCopy
~~~

list에서 확인한 성공 실행 ID로 RUN_ID를 바꿔 실행한다.

~~~powershell
python -B aircraft.py verify ../fleet/BellCopy RUN_ID
~~~

verify는 보관한 CAD 폴더의 파일과 기록을 대조한다. Fusion 화면을 열지 않는다. 다른 PC에서는 절대 경로가 남은 과거 run.py를 직접 실행하지 않는다.

## 결과 ZIP을 받았을 때

1. 전달자가 보낸 실행 ID와 단계가 맞는지 확인한다. 도구가 있으면 아래 명령으로 ZIP을 풀기 전에 파일 5개의 해시를 대조한다. 파일명은 실제 받은 ZIP 경로로 바꾼다. Python 3.12만 필요하다. 이 검사는 발신자 신원을 인증하지 않는다.
2. ZIP을 새 폴더에 푼다. delivery.json, layout.f3d, view.png, plan.png, side.png, front.png를 확인한다. preview는 열린 면이 있을 수 있고 closed는 폐쇄 단계를 거친 결과다.
3. Fusion에서 파일 열기를 선택하고 컴퓨터에서 열기로 압축을 푼 layout.f3d를 선택한다. 모델이 화면에 들어오도록 전체 맞춤한 뒤 브라우저의 바디와 타임라인, 경고 여부를 확인한다. 별도 저장이 필요하면 새 이름으로 저장한다.
4. 사선과 삼면 화면을 대조한다. 동봉 예제를 그대로 실행했다면 최초안은 Bell 14개, A-4F 20개 바디다. 두 예제 모두 폐쇄 후 표시 솔리드가 1개다. 편집 후 재개방은 별도 사본으로 시험한다.

~~~powershell
python -B verify_delivery.py ../received/Bell.zip
~~~

결과 ZIP만으로도 F3D를 열 수 있다. 도면·입력·설계 판단을 포함한 재실행에는 프로젝트 전체가 필요하다.

## 오류가 발생하면

- missing project.json이 나오면 프로젝트 루트 경로를 확인하고 위 표의 전체 폴더를 복원한다. design만 복사하면 실행 정보를 읽을 수 없다.
- missing parts ['Glazing']이면 필수 목록에 있는 유리면이 생성 정의에 없다. layout.features의 이름과 정의를 복원하고 validate를 다시 실행한다. required에서 항목을 지워 검사를 통과시키지 않는다.
- bridge.py tools가 시간 초과되면 Fusion과 로컬 MCP 서버 실행 여부, 127.0.0.1의 27182 포트 접근 권한을 확인한다. 실행 중 연결이 끊기면 Fusion 작업 완료 여부와 runs의 기록부터 확인한다.
- changed file이나 incomplete가 나오면 기존 기록을 덮어쓰지 않는다. 원본 백업 또는 새 실행의 결과와 비교한다.
