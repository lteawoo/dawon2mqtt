import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  ChevronRight,
  FlaskConical,
  PlugZap,
  Radio,
  RefreshCw,
  Route,
  ShieldCheck,
} from "lucide-react";

type Path = "app" | "mqtt" | "spare";
type Action = "keep" | "observe" | "no_setup" | "lab";
type Scenario = "reconnect" | "mismatch" | "silence";
type Step = { event: string; watts: number | null; ok: boolean };
type Exercise = { passed: boolean; steps: Step[] };
type Guide = {
  setup: Exercise | null;
  firmware: string | null;
  routes: Record<"default" | "exact", Record<Path, Action>>;
  exercises: Record<Scenario, Exercise>;
};
type Catalog = { models: Record<string, Guide> };
type Props = { en: boolean; back: () => void };

async function readCatalog(): Promise<Catalog> {
  const response = await fetch("/api/v1/onboarding");
  if (!response.ok) throw new Error();
  const result = await response.json();
  if (!result?.models || !Object.keys(result.models).length) throw new Error();
  return result;
}

export function GuideButton({ en, open }: { en: boolean; open: () => void }) {
  return (
    <button className="guide-entry" onClick={open}>
      <Route aria-hidden />
      {en ? "Check plug compatibility" : "내 플러그 연결 방법 확인"}
      <ChevronRight aria-hidden />
    </button>
  );
}

export function ConnectionGuide({ en, back }: Props) {
  const t = (kr: string, us: string) => (en ? us : kr);
  const [model, setModel] = useState("");
  const [version, setVersion] = useState("");
  const [path, setPath] = useState<Path>("app");
  const [scenario, setScenario] = useState<Scenario | "setup" | "">("");
  const { data, isError, refetch } = useQuery({
    queryKey: ["onboarding"],
    queryFn: readCatalog,
    retry: false,
    staleTime: Infinity,
  });
  const guide = data?.models[model];
  const exact = guide?.firmware && guide.firmware === version.trim();
  const action = guide?.routes[exact ? "exact" : "default"][path];
  const result =
    scenario === "setup"
      ? action === "lab" && guide?.setup
      : scenario && guide?.exercises[scenario];
  const trace = useRef<HTMLDivElement>(null);
  useEffect(() => {
    trace.current?.scrollIntoView({ block: "nearest" });
  }, [scenario]);
  const actions = {
    keep: [
      t("기존 연결 유지", "Keep your current connection"),
      t(
        "앱에서 기기를 가져올 수 없습니다. 로컬 서버와 함께 쓸 수 있는지도 확인되지 않았습니다. 플러그를 초기화하지 마세요.",
        "App import is unavailable. Running both services together is unverified. Leave the plug connected.",
      ),
    ],
    observe: [
      t("MQTT 수신 확인", "Check incoming MQTT reports"),
      t(
        "시험 브로커에 다원 메시지가 들어오면 기기 목록을 만들 수 있습니다. 설정으로 돌아가 브로커 연결을 준비하세요.",
        "If your test broker receives compatible messages, return to setup to configure the broker and prepare an inventory.",
      ),
    ],
    lab: [
      t("여분 기기에서만 시험 가능", "Spare plug only"),
      t(
        "라벨과 앱에서 모델·펌웨어를 확인하세요. 초기 설정은 Wi-Fi와 서버 정보를 덮어씁니다. 복원 방법을 확인한 뒤 독립 시험망에서만 진행하세요.",
        "Confirm the label and firmware. Setup overwrites Wi-Fi and server settings. Plan recovery before using an isolated lab.",
      ),
    ],
    no_setup: [
      t("초기 설정 미지원", "Setup unavailable"),
      t(
        "이 조합에서는 Wi-Fi나 서버 정보를 등록할 수 없습니다. 이미 전송 중인 호환 MQTT 메시지만 읽을 수 있습니다.",
        "Wi-Fi and server setup are unavailable. This profile can only read existing compatible MQTT reports.",
      ),
    ],
  };
  const events: Record<string, string> = {
    unconfirmed: t(
      "응답이 없으면 성공 처리 안 함",
      "Missing confirmation detected",
    ),
    acknowledged: t(
      "별도 시험에서 설정 응답 확인",
      "Confirmation in a separate run",
    ),
    registered: t("모델 일치", "Model matched"),
    blocked: t("다른 모델의 측정값 차단", "Mismatched model blocked"),
    reading: t("첫 측정값 수신", "First reading"),
    disconnected: t("연결 끊김", "Disconnected"),
    retained_ignored: t("재연결 후 이전 값 무시", "Retained reading ignored"),
    expired: t("기존 측정값 만료", "Reading expired"),
    fresh_zero: t("새 측정값 수신", "Fresh reading"),
  };
  return (
    <div className="setup connection-guide">
      <button autoFocus className="quiet" onClick={back}>
        <ArrowLeft />
        {t("설정으로 돌아가기", "Back to setup")}
      </button>
      <small>
        {t(
          "플러그에 접속하거나 설정을 바꾸지 않습니다.",
          "Uses your input only. No device access or settings changes.",
        )}
      </small>
      {isError ? (
        <div className="notice" role="alert">
          {t(
            "지원 목록을 불러오지 못했습니다.",
            "Could not load device profiles.",
          )}
          <button className="quiet" onClick={() => void refetch()}>
            <RefreshCw />
            {t("다시 시도", "Retry")}
          </button>
        </div>
      ) : !data ? (
        <small role="status">{t("목록 불러오는 중", "Loading profiles")}</small>
      ) : (
        <>
          <div className="guide-fields">
            <label className="profile-picker">
              {t("모델", "Model")}
              <select
                value={model}
                onChange={(e) => {
                  setModel(e.target.value);
                  setVersion("");
                  setScenario("");
                  setPath("app");
                }}
              >
                <option value="">{t("모델 선택", "Choose model")}</option>
                {Object.keys(data.models).map((k) => (
                  <option key={k} value={k}>
                    {k.replace("_", "-")}
                  </option>
                ))}
                <option value="unknown">
                  {t("목록에 없음", "Not listed")}
                </option>
              </select>
            </label>
            <label className="profile-picker">
              {t("펌웨어", "Firmware")}
              <input
                disabled={!guide}
                placeholder={t("선택 입력", "Optional")}
                maxLength={16}
                autoComplete="off"
                value={version}
                onChange={(e) => {
                  setVersion(e.target.value);
                  setScenario("");
                }}
              />
            </label>
          </div>
          {model === "unknown" && (
            <div className="notice" role="status">
              {t(
                "지원하지 않는 모델입니다. 비슷한 모델로 대신 설정하지 마세요.",
                "Unsupported model. Do not substitute a similar model.",
              )}
            </div>
          )}
          {guide && action && (
            <>
              <label className="profile-picker">
                {t("현재 사용 환경", "Current setup")}
                <select
                  value={path}
                  onChange={(e) => {
                    setPath(e.target.value as Path);
                    setScenario("");
                  }}
                >
                  <option value="app">
                    {t(
                      "제조사 앱 또는 SmartThings",
                      "Vendor app or SmartThings",
                    )}
                  </option>
                  <option value="mqtt">
                    {t(
                      "다원 메시지가 들어오는 MQTT 브로커",
                      "MQTT broker with Dawon reports",
                    )}
                  </option>
                  <option value="spare">
                    {t("별도 시험용 플러그", "Spare lab plug")}
                  </option>
                </select>
              </label>
              <section className="guide-result" aria-live="polite">
                <b>
                  <ShieldCheck />
                  {actions[action][0]}
                </b>
                <p>{actions[action][1]}</p>
                <div>
                  <Radio />
                  {t(
                    "수신하려면 호환 MQTT 브로커 필요",
                    "Requires compatible MQTT reports",
                  )}
                </div>
                {path !== "spare" && (
                  <div>
                    <PlugZap />
                    {exact
                      ? t(
                          "초기 설정은 여분 기기 전용",
                          "Experimental setup on spare plugs only",
                        )
                      : t("초기 설정 미지원", "No initial setup")}
                  </div>
                )}
                {action === "observe" && (
                  <button className="quiet" onClick={back}>
                    <ArrowLeft />
                    {t("브로커 설정 보기", "View broker setup")}
                  </button>
                )}
              </section>
              <h3>
                <FlaskConical />
                {t("연결 모의 시험", "Connection simulation")}
              </h3>
              <small>
                {t(
                  "가상 기기로 시험합니다. 실제 연결 상태는 바뀌지 않습니다.",
                  "Synthetic data only. This cannot verify a physical plug.",
                )}
              </small>
              <label className="profile-picker">
                <span className="sr-only">{t("시험 상황", "Scenario")}</span>
                <select
                  value={scenario}
                  onChange={(e) =>
                    setScenario(e.target.value as Scenario | "setup" | "")
                  }
                >
                  <option value="">
                    {t("시험 상황 선택", "Choose a scenario")}
                  </option>
                  {action === "lab" && guide.setup && (
                    <option value="setup">
                      {t("초기 설정 응답 확인", "Setup confirmation")}
                    </option>
                  )}
                  <option value="reconnect">
                    {t("연결 끊김과 복구", "Disconnect and reconnect")}
                  </option>
                  <option value="mismatch">
                    {t("등록 모델 불일치", "Registration mismatch")}
                  </option>
                  <option value="silence">
                    {t("장시간 미수신", "Missing readings")}
                  </option>
                </select>
              </label>
              {result && (
                <div className="guide-trace" ref={trace} role="status">
                  <b>
                    {result.passed
                      ? t("모의 시험 통과", "Simulation passed")
                      : t("모의 시험 실패", "Simulation failed")}
                  </b>
                  {scenario === "setup" && (
                    <small>
                      {t(
                        "설정 응답만 확인합니다. Wi-Fi 접속과 측정값 수신은 별도입니다.",
                        "Only setup replies are tested. Wi-Fi and actual reports remain unverified.",
                      )}
                    </small>
                  )}
                  <ol>
                    {result.steps.map((s) => (
                      <li key={s.event} data-ok={s.ok}>
                        {s.ok ? (
                          <CheckCircle2 aria-label={t("통과", "Passed")} />
                        ) : (
                          <AlertCircle aria-label={t("실패", "Failed")} />
                        )}
                        {events[s.event]}
                        {scenario !== "setup" && (
                          <strong>
                            {s.watts === null ? "—" : s.watts + " W"}
                          </strong>
                        )}
                      </li>
                    ))}
                  </ol>
                </div>
              )}
            </>
          )}
        </>
      )}
    </div>
  );
}
