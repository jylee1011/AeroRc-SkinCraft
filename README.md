# AeroRc-SkinCraft 1.0.0

RC 고정익의 편집 가능한 Fusion 외피를 만드는 정식판. 엔진 rc_cad 0.13.0. 설계자가 해석한 단면과 배치를 사용한다. 내부 구조, 비행 안전, 제작 적합성은 평가하지 않는다.

처음 사용하는 경우 [프로젝트 복사·문제 해결·수신자 안내](HANDOFF.md)를 함께 읽는다. [변경 기록](CHANGELOG.md)에서 검증 범위를 확인한다.

## 다운로드

[정식 ZIP](https://github.com/jylee1011/AeroRc-SkinCraft/raw/v1.0.0/dist/AeroRc-SkinCraft-1.0.0.zip) · [SHA-256](https://github.com/jylee1011/AeroRc-SkinCraft/blob/v1.0.0/dist/AeroRc-SkinCraft-1.0.0.zip.sha256) · [GitHub 저장소](https://github.com/jylee1011/AeroRc-SkinCraft)

저장소를 복제했다면 루트에서 바로 실행할 수 있다. Git을 사용하지 않는 경우 정식 ZIP과 체크섬을 받는다. 저장소의 소스 전체 ZIP과 정식 ZIP은 해시가 다르다.

## 시작

Windows에서 배포 ZIP과 함께 받은 .sha256의 값이 Get-FileHash 결과와 일치하는지 확인한다. ZIP을 쓰기 가능한 짧은 경로에 풀고 이 문서가 있는 폴더에서 실행한다. Python 3.12와 NumPy·Pillow를 사용한 환경에서 시험했다. Fusion 실행에는 Autodesk Fusion과 127.0.0.1 포트 27182에서 fusion_mcp_execute를 제공하는 로컬 MCP 서버가 필요하다. Fusion 및 서버는 동봉하지 않는다. 신뢰하는 도구와 입력만 사용하고 Fusion의 다른 작업은 먼저 저장한다.

```powershell
python -m pip install -r requirements.txt
python -B aircraft.py doctor
python -B bridge.py tools
python -B aircraft.py init ../fleet/Bell --example bell
python -B aircraft.py validate ../fleet/Bell
python -B aircraft.py preview ../fleet/Bell
python -B aircraft.py list ../fleet/Bell
```

doctor는 배포 파일과 예제를 오프라인 검사한다. tools는 로컬 서버 연결을 확인한다. 예제는 bell, a4f, f104, f4u, mig15다. 기존 폴더는 초기화하지 않는다. [설계 입력](DESIGN-INPUT.md)을 참고해 design/layout.json을 편집한다. references에 원자료를 보관하고 DESIGN.md에 설계 의도를 적는다.

## 최초안 검토와 별도 폐쇄

runs 아래 실행 ID별 cad 폴더의 view.png, plan.png, side.png, front.png와 layout.f3d를 검토한다. preview는 열린 면과 별도 바디를 허용한다. checked는 기록 검사를 통과했다는 뜻이다. 기종 특징과 비례는 원도와 별도로 대조한다.

아래 PREVIEW_ID와 CLOSED_ID는 list에서 확인한 실제 실행 ID로 바꾼다. close는 지정한 최초안 사본과 현재 design/close.json을 사용한다. Bell과 A-4F만 예제 폐쇄 계획이 있다. 형상이 달라지면 결합 순서를 다시 판단한다.

```powershell
python -B aircraft.py close ../fleet/Bell PREVIEW_ID
python -B aircraft.py verify ../fleet/Bell CLOSED_ID
python -B aircraft.py export ../fleet/Bell CLOSED_ID
```

verify는 저장 기록과 파일 해시를 재검산한다. Fusion을 다시 열지 않는다. export는 선택한 실행의 F3D와 네 화면, 전달 목록만 exports에 ZIP으로 만든다. preview를 내보내면 열린 최초안임을 알린다. 자동 전송은 없다. CAD 내부 메타데이터와 원자료 권리는 공유 전에 확인한다.

## 보존과 복구

각 실행은 입력 사본, 자료 해시, 상위 실행 ID, 엔진 사본, 로그와 결과를 별도 보존한다. 실패 기록을 지우지 말고 새 실행을 만든다. 연결 시간 초과 시 Fusion에서 기존 작업의 완료 여부부터 확인한다. CAD 사본을 손으로 수정할 때는 runs 밖에 새 개정본을 만든다. 변경 이력을 DESIGN.md에 남긴다.

백업할 때 프로젝트 전체와 사용한 배포 ZIP을 함께 보관한다. exports만으로 설계 과정을 복원할 수 없다. 로컬 절대 경로가 남는 run.py는 다른 컴퓨터에서 직접 실행하지 않는다. 이전 실행의 해시를 보존하고 같은 버전의 도구로 새 실행을 만든다. 도구 교체는 새 폴더에 압축을 풀어 수행한다. 도구와 예제의 공개 재배포 권한은 별도로 확인한다.
