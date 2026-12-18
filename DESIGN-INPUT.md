# 외형 설계 입력

시작점은 [Bell 예제](examples/bell.json)다. version 1, unit mm, X는 기수에서 후방, Y는 우측, Z는 위쪽이다. examples의 다섯 기종은 기존 판독 사례다. 새 기체에서는 좌표, 선택 단면, 보호점, 검사점, 부품 목록을 기체별로 다시 정한다. 원도 이미지나 메시만 넣어 자동 완성하는 기능은 없다.

- sections는 단면 이름과 XYZ 점의 대응이다. profiles에 실제 사용할 단면을 순서대로 넣는다. 각 단면에서 같은 의미의 하부·측면·상부 점을 보호한다. rails 3과 필수 부품 목록을 지정하고 추가 폭 보강점이 없는 경우 기본 P 연동을 사용한다. validate로 점과 순서의 유효성을 확인한다.
- layout.foils의 rows는 [Y, 앞전 X, 뒷전 X, 중심 Z, 반두께]다. 수직 익면은 [Z, 앞전 X, 뒷전 X, 중심 Y, 반두께]다. 수평 익면은 좌우로 복제한다. straight는 기준 두 행의 0부터 시작하는 인덱스다. 굽힘을 가로질러 적용하지 않는다. [F4U](examples/f4u.json)의 구간 분리와 [F-104](examples/f104.json)의 직선을 비교한다.
- layout.features에서 arch는 등선, side는 측면 돌출, glazing은 유리면이다. layout.required는 모델 밖에서 독립적으로 정한 필수 바디 이름 목록이다. 복제 이름도 적는다. 검사를 통과하기 위해 누락된 역할을 지우지 않는다.
- [폐쇄 예제](examples/bell-close.json)는 기존 바디를 순서대로 사용한다. stitch는 봉합, cap은 단부 막기, bridge는 길이 방향 경계 연결, join은 솔리드 합치기다. [A-4F](examples/a4f-close.json)의 union_cells는 예상 셀 수와 체적 증가 범위를 검증한다. 다른 기체에 같은 값을 복사하지 않는다. 닫기 명령의 현재 목표는 표시되는 단일 솔리드다.

실제 파라미터 편집은 Fusion 이력에서 수행한다. 사본에서 변경·복원 각각을 다시 열고 결합과 연동을 확인한다. 별도 section-plan 및 section-edit 명령은 단면 평행 이동용이다. 예제 [a4f-tip](examples/a4f-tip.json)은 해당 이름과 치수가 존재하는 설정본이 전제다. 새 폐쇄본에 같은 이름을 가정하지 않는다. 동적 주익 검사는 독립된 대칭 패널과 단일 맞춤 스플라인을 대상으로 한다.
