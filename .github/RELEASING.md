# AeroRc-SkinCraft 배포 절차

[Package and release](https://github.com/jylee1011/AeroRc-SkinCraft/actions/workflows/release.yml)에서 새 버전 태그를 처리한다. 이 워크플로가 포함된 커밋을 사용한다. 브랜치에 커밋만 올리거나 태그를 로컬에만 만들면 게시되지 않는다.

## 배포 전 확인

1. 출시하려는 커밋에서 변경 기록과 사용 설명서를 검토한다. Fusion을 사용하는 기능 변경은 별도 환경에서 CAD 생성과 재개방을 먼저 확인한다. Actions의 검사는 Fusion을 실행하지 않는다.
2. Actions에서 **Package and release → Run workflow**를 선택한다. 시험할 태그 이름을 입력한다. 수동 실행은 태그와 릴리스를 만들지 않는다. 완료된 실행의 verified-package 아티팩트는 7일간 보관된다. 아티팩트 안의 ZIP과 체크섬이 배포 파일이다.
3. 검토를 마친 커밋에 새 태그를 만들고 GitHub로 푸시한다. 아래 PowerShell 예시의 버전은 실제 새 버전으로 바꾼다.

~~~powershell
$tag = 'v1.0.1'
git tag -a $tag -m "AeroRc-SkinCraft $tag" HEAD
if ($LASTEXITCODE -eq 0) { git push origin "refs/tags/$tag" }
~~~

한 번에 태그 하나씩 보낸다. 태그를 삭제하거나 기존 태그를 이동하는 작업은 게시 대상에서 제외한다. 태그가 가리키는 코드가 게시 권한을 받으므로 신뢰하는 커밋에만 태그를 만든다.

## 버전 규칙

- 정식판은 v1.2.3 형식이다. 기존 정식판보다 낮은 버전은 Latest로 승격하지 않는다. [최신 정식판 다운로드](https://github.com/jylee1011/AeroRc-SkinCraft/releases/latest)는 계속 사용할 수 있다.
- 사전판은 v1.2.3-alpha.1, v1.2.3-beta.1, v1.2.3-rc.1 형식이다. 사전판으로 표시하고 Latest로 지정하지 않는다. 숫자는 0 이외에 앞자리 0을 허용하지 않는다.
- 배포 ZIP 내부 제품 버전, CLI 표시, MCP 클라이언트 버전, 주요 문서 제목에는 태그에서 v를 제외한 값을 넣는다. 엔진 버전, 과거 기록과 Git 작업 트리는 자동으로 변경하지 않는다. GitHub의 Source code와 dist의 과거 ZIP 대신 Releases의 Assets에서 새 버전을 받는다.

## 검증과 실패 처리

자동 빌드는 제품 소스·예제·스킬·설명서·스크린샷을 선별한다. ZIP 내부 SHA256.json과 외부 .zip.sha256을 매번 다시 만든다. 압축 해제 후 doctor, 5기종 init 및 validate와 버전 검사를 실행한다. doctor는 예제 폐쇄 계획도 검사한다. 게시 작업은 아티팩트를 다시 받아 소스 및 해시를 대조한다.

깃허브 기본 토큰으로 초안을 만든 뒤 ZIP과 SHA-256 파일을 첨부한다. 두 파일의 이름·크기·상태·해시와 태그를 확인한 뒤 공개한다. 초안 생성 후 업로드가 중단되면 같은 태그의 실패한 Actions 실행에서 **Re-run failed jobs**를 사용한다. 같은 커밋과 ZIP 해시에 해당하는 자동 초안만 이어서 처리한다. 손상되거나 예상 밖의 첨부물, 수동 릴리스와 충돌하면 게시를 중단한다. 이미 공개된 릴리스는 덮어쓰지 않는다.

로컬 검사에는 Python 3.12와 requirements.txt가 필요하다. 출력은 새 폴더를 지정한다.

~~~powershell
python -B -m unittest discover -s tools -p 'test_*.py' -v
python -B tools/release.py build v1.2.3-rc.1 ../test-package
python -B tools/release.py verify v1.2.3-rc.1 ../test-package
~~~
