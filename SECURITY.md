# Security

## Reporting a problem

Use [GitHub private vulnerability reporting](https://github.com/lteawoo/dawon2mqtt/security/advisories/new) when available. If the form is unavailable, request a private contact method in a public issue without including any technical details of the vulnerability.

Provide the affected version, expected and observed behavior, and a minimal example with synthetic values. Omit real SSIDs, device IDs, addresses, broker credentials, telemetry, original logs and screenshots. Rotate any credentials already disclosed.

The current development branch is the target for security fixes during the preview. No previous version has a guaranteed maintenance window.

## Operating boundaries

- Keep the dashboard on the local machine. It has no authentication. Do not forward the port, expose it through a proxy, or point it at untrusted files.
- Use a dedicated service account. Keep health files, backup data, checkpoints and broker credentials in private directories. Use separate read-only mounts for the configuration and credentials.
- Prefer TLS with an explicit CA and separate broker accounts. Restrict each account to the topics it needs. A publisher allowed to write to the command topic can request a real power change when control is enabled.
- The setup access point and the trial MQTT transport use plaintext. Never enter production credentials. Use only an isolated, disposable test network and an unloaded spare plug. Server changes can require vendor re-enrollment.
- Do not use relay control for critical equipment. A command timeout does not establish the physical state. Verify it independently.

- Enable `--setup-config` only on a trusted computer. A local process can obtain the same session token as your browser. Keep the configuration, inventory and unencrypted `.setup.bak` in a private directory. Use only trusted UI builds and local inventory files. With `--check-connections`, the dashboard contacts the configured hosts at startup.

## 설정 파일 보호

신뢰하는 컴퓨터에서만 `--setup-config`를 사용하세요. 같은 컴퓨터의 다른 프로그램도 브라우저와 같은 세션 토큰을 받을 수 있습니다. 설정 파일과 기기 목록, 암호화되지 않은 `.setup.bak` 파일은 본인만 접근할 수 있는 폴더에 두세요. 출처를 확인한 화면과 기기 목록만 사용하세요. `--check-connections`를 지정하면 관리 화면을 시작할 때 설정에 적힌 서버로 접속합니다.

## 보안 신고

가능하면 위의 비공개 신고 양식을 이용하세요. 양식을 사용할 수 없다면 공개 이슈에서 비공개 연락 방법만 요청하세요. 기기 식별자, 실제 계정 정보, 원본 로그는 올리지 마세요. 로컬 진단 화면에는 인증이 없으므로 외부에 노출하지 마세요.

## Local broker profiles

Use a private directory accessible only to the service owner. The optional setup screen writes a sibling `.brokers.json` file and private `mqtt-*` directories with **plaintext** password files and public CA certificates. Adding a profile writes these files immediately. Restoring a configuration does not delete profiles. Never commit or share them, discovery output or rule journals. Keep local connection details out of issue reports. Restrict discovery to a dedicated broker namespace. Review cleanup before enabling writes.

연결 설정은 서버의 설정 파일 옆에 `.brokers.json` 파일과 `mqtt-*` 폴더로 저장됩니다. **비밀번호는 별도 파일에 평문으로 저장됩니다.** 본인만 접근할 수 있는 폴더를 사용하세요. 연결을 추가하는 즉시 저장되며 설정을 되돌려도 남습니다. 연결 정보, 탐색 결과, 규칙 관리 파일을 공유하지 마세요. 외부 항목을 지우기 전에 정리 대상을 확인하세요.
