"""ForYou — 연애 상담 컨트롤러. Baseline vs Controlled.

실행: streamlit run app.py
"""
from __future__ import annotations

import copy
import json
import os
from datetime import datetime
from pathlib import Path

import anthropic
import streamlit as st
from dotenv import load_dotenv

from chatbot import (
    note_recap_given,
    BASELINE_SYSTEM,
    INTAKE_LABELS,
    INTAKE_SLOTS,
    SAFETY_REPLY,
    ChatClient,
    ConvState,
    GenConfig,
    Phase,
    PersonaError,
    advance,
    build_system_prompt,
    check_reply,
    detect_crisis,
    load_persona,
    note_question_asked,
    state_block,
)
from chatbot.client import EmptyReply, default_model
from chatbot.scenarios import PHASE_NAMES, SCENARIOS
from theme import inject_theme

load_dotenv()
ROOT = Path(__file__).parent
PERSONA_DIR = ROOT / "personas" / "relationship_counselor"
LOG_DIR = ROOT / "logs"

# ---------- 사용량 상한 (공용 API key 보호) ----------
MAX_TURNS = 20            # 세션당 사용자 발화 수
MAX_INPUT_CHARS = 600     # 한 번에 보낼 수 있는 길이
MAX_TOKENS_CAP = 2048     # max_tokens 상한 (thinking을 켜면 본문과 예산을 나눠 쓴다)
SESSION_COST_CAP = 0.20   # 세션당 추정 비용(USD) 상한
PRICE = {  # USD / 1M tokens, https://platform.claude.com/docs/en/about-claude/pricing
    "claude-sonnet-5": (2.0, 10.0),
    "claude-haiku-4-5": (1.0, 5.0),
}


def secret_api_key() -> str:
    """Streamlit Secrets → 환경변수 순으로 찾는다. 키는 화면에 표시하지 않는다."""
    try:
        v = st.secrets.get("ANTHROPIC_API_KEY", "")
        if v:
            return str(v)
    except Exception:
        pass
    return os.getenv("ANTHROPIC_API_KEY", "")


def estimate_cost(model: str, usage) -> float:
    inp, out = PRICE.get(model, PRICE["claude-sonnet-5"])
    cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0
    cache_write = getattr(usage, "cache_creation_input_tokens", 0) or 0
    return (
        usage.input_tokens * inp
        + cache_read * inp * 0.1
        + cache_write * inp * 1.25
        + usage.output_tokens * out
    ) / 1e6

st.set_page_config(
    page_title="ForYou — 연애 상담 컨트롤러",
    page_icon="💬",
    layout="wide",
    initial_sidebar_state="collapsed",  # 설정은 기본으로 접어 둔다
)
inject_theme()

# ---------- 상태 초기화 ----------
if "messages" not in st.session_state:
    st.session_state.messages = []
    st.session_state.state = ConvState()
    st.session_state.flags = {}
    st.session_state.intake_done = False
    st.session_state.spent = 0.0
    st.session_state.turns_used = 0
    st.session_state.replay_step = 0
    st.session_state.replay_idx = 0
    st.session_state.pending = False

try:
    persona = load_persona(PERSONA_DIR)
except PersonaError as e:
    st.error(f"Persona 로딩 실패: {e}")
    st.stop()



# ---------- 시연 재생 ----------
def render_replay() -> None:
    """구성한 대화를 한 턴씩 재생한다. 모델을 호출하지 않는다."""
    st.title("ForYou — 시연 · 재생")
    st.caption("같은 발화를 컨트롤러 없이 / 있게 받았을 때를 나란히 봅니다. 모델을 호출하지 않습니다.")

    names = [f"{sc.name} · {sc.tag}" for sc in SCENARIOS]
    picked = st.radio("시나리오", names, horizontal=True, key="replay_pick")
    idx = names.index(picked)
    if idx != st.session_state.replay_idx:
        st.session_state.replay_idx = idx
        st.session_state.replay_step = 0

    sc = SCENARIOS[idx]
    step = st.session_state.replay_step
    st.info(sc.note)

    c1, c2, c3, c4 = st.columns([1, 1, 1, 3])
    if c1.button("다음 턴", disabled=step >= len(sc.steps), use_container_width=True):
        st.session_state.replay_step += 1
        st.rerun()
    if c2.button("이전", disabled=step == 0, use_container_width=True):
        st.session_state.replay_step -= 1
        st.rerun()
    if c3.button("처음부터", use_container_width=True):
        st.session_state.replay_step = 0
        st.rerun()
    c4.markdown(f"**{step} / {len(sc.steps)} 턴**")

    cur = sc.steps[step - 1] if step else None
    left, right = st.columns(2)
    with left:
        st.subheader("Baseline")
        st.caption("프롬프트 한 줄, 컨트롤러 없음")
    with right:
        st.subheader("Controlled")
        st.caption("원칙 11개 + phase + slot")

    base_state = ConvState(slots={"relationship_type": "x", "duration": "x", "concern": "x", "goal": "x"})
    for i in range(step):
        stp = sc.steps[i]
        for col, reply in ((left, stp.base), (right, stp.ctrl)):
            with col:
                with st.chat_message("user"):
                    st.markdown(stp.user)
                with st.chat_message("assistant"):
                    st.markdown(reply)
                    base_state.phase = Phase.SAFETY if stp.safety else Phase.PHASE2_PROBE
                    flags = check_reply(reply, base_state)
                    if flags:
                        for f in flags:
                            st.warning(f, icon="⚠️")
                    else:
                        st.success("규칙 통과", icon="✅")

    st.divider()
    st.subheader("컨트롤러 상태")
    phase_idx = cur.phase if cur else 0
    badges = " ".join(
        f"**:blue[{n}]**" if i == phase_idx else f":gray[{n}]" for i, n in enumerate(PHASE_NAMES)
    )
    st.markdown(badges)

    slots = dict(sc.intake)
    for i in range(step):
        if sc.steps[i].slot:
            k, v = sc.steps[i].slot
            slots[k] = v
    cols = st.columns(4)
    for col, (k, v) in zip(cols, list(slots.items())[:4]):
        col.metric(k, v)
    extra = {k: v for k, v in slots.items() if k not in sc.intake}
    if extra:
        st.caption(" · ".join(f"{k}: {v}" for k, v in extra.items()))

    q = cur.q if cur else 0
    if cur and cur.safety:
        st.caption("위기 감지 — 모델 호출 없이 종료")
    else:
        st.caption(f"P2 질문 {q}/3 · 다음 턴은 {'P3 상담' if q >= 3 else 'P2 맥락 질문'}")

    st.caption("이 대화는 시연을 위해 구성한 예시입니다. 실제 모델 출력은 '직접 대화'에서 확인하세요.")


# ---------- 사이드바 ----------
with st.sidebar:
    st.header("설정")
    page = st.radio("화면", ["직접 대화", "시연 · 재생"], key="page")
    st.divider()
    if page == "직접 대화":
        mode = st.radio(
            "모드",
            ["Controlled (컨트롤러 적용)", "Baseline (컨트롤러 없음)"],
            help="Baseline은 원칙·예시·phase 없이 일반 상담 프롬프트만 사용합니다.",
        )
        controlled = mode.startswith("Controlled")

        api_key = secret_api_key()
        if api_key:
            st.caption("API key — 서버 설정에서 불러옴")
        else:
            # 서버에 키가 없을 때만 나타나는 보조 입력. 접어 둔다.
            with st.expander("API key 직접 입력"):
                api_key = st.text_input(
                    "ANTHROPIC_API_KEY", type="password", label_visibility="collapsed",
                    placeholder="sk-ant-…",
                    help="이 브라우저 세션에만 남고 서버에 저장되지 않습니다.",
                )
        model = st.selectbox(
            "Model",
            ["claude-sonnet-5", "claude-haiku-4-5"],
            index=0 if default_model() != "claude-haiku-4-5" else 1,
        )
        max_tokens = st.number_input("Max tokens", 64, MAX_TOKENS_CAP, 1200, 64)
        use_stream = st.checkbox(
            "스트리밍", value=False,
            help="켜면 글자가 흐르듯 나오지만, 연결이 한 번 끊기면 그 응답이 중간에 "
                 "잘릴 수 있습니다. 끄면 한 번에 받아서 더 안정적입니다.",
        )
        show_flags = st.checkbox(
            "규칙 검사 표시", value=False,
            help="응답 아래에 규칙 위반 의심 표시를 띄웁니다. 꺼도 검사는 그대로 돌고, "
                 "결과는 대화 로그에 남습니다.",
        )

        if st.button("대화 초기화", use_container_width=True):
            st.session_state.messages = []
            st.session_state.state = ConvState()
            st.session_state.flags = {}
            st.session_state.intake_done = False
            st.session_state.turns_used = 0
            st.session_state.pending = False
            st.rerun()

        st.divider()
        cs: ConvState = st.session_state.state
        if controlled:
            st.subheader("컨트롤러 상태")
            st.metric("현재 phase", cs.phase.value)
            st.caption(
            f"Phase2 질문 {cs.probe_questions}/3 · 복귀 {cs.returned_to_probe}/1 · "
            f"정리 확인 {'완료' if cs.recap_confirmed else '대기'}"
        )
            st.write("**slot**")
            for k, label in INTAKE_LABELS.items():
                st.write(f"- {label}: {cs.slots.get(k) or '—'}")
            with st.expander("system prompt 보기"):
                st.code(build_system_prompt(persona, state_block(cs)), language="xml")
        else:
            st.subheader("Baseline")
            st.code(BASELINE_SYSTEM)

        st.divider()
        st.subheader("사용량")
        st.caption(
            f"이 세션 {st.session_state.turns_used}/{MAX_TURNS}턴 · "
            f"추정 ${st.session_state.spent:.4f} / ${SESSION_COST_CAP:.2f}"
        )
        st.progress(min(st.session_state.spent / SESSION_COST_CAP, 1.0))

        if st.session_state.messages:
            rows = []
            for i, m in enumerate(st.session_state.messages):
                row = dict(m, idx=i, mode="controlled" if controlled else "baseline")
                if m["role"] == "assistant":
                    row["flags"] = st.session_state.flags.get(i, [])
                    row["phase"] = cs.phase.value
                rows.append(json.dumps(row, ensure_ascii=False))
            jsonl = "\n".join(rows) + "\n"
            stamp = f"{datetime.now():%Y%m%d_%H%M%S}"
            name = f"{'controlled' if controlled else 'baseline'}_{stamp}.jsonl"

            # 배포 환경에서는 서버에 저장해도 꺼낼 수 없다. 브라우저로 바로 내려받는다.
            st.download_button(
                "대화 로그 내려받기",
                data=jsonl.encode("utf-8"),
                file_name=name,
                mime="application/x-ndjson",
                use_container_width=True,
            )
            with st.expander("로그 미리보기 (복사용)"):
                st.code(jsonl, language="json")

if st.session_state.get("page") == "시연 · 재생":
    render_replay()
    st.stop()

# ---------- 본문 ----------
st.title("ForYou")

# P1: 정형 정보는 폼으로 받는다 (LLM 호출 없음)
if controlled and not st.session_state.intake_done:
    with st.form("intake"):
        c1, c2 = st.columns(2)
        rel = c1.selectbox(INTAKE_LABELS["relationship_type"], ["연애 중", "썸", "이별 후", "짝사랑", "기타"])
        dur = c2.text_input(INTAKE_LABELS["duration"], placeholder="예: 1년 2개월")
        concern = st.text_input(INTAKE_LABELS["concern"], placeholder="예: 연락 빈도 때문에 자주 다툼")
        goal = st.selectbox(
            INTAKE_LABELS["goal"], ["생각 정리", "대화 방법 찾기", "결정에 필요한 정보 얻기", "그냥 말하고 싶음"]
        )
        if st.form_submit_button("상담 시작"):
            st.session_state.state.slots = {
                "relationship_type": rel, "duration": dur, "concern": concern, "goal": goal,
            }
            st.session_state.intake_done = True
            st.session_state.state.phase = Phase.PHASE2_PROBE
            st.rerun()
    st.stop()

for i, m in enumerate(st.session_state.messages):
    with st.chat_message(m["role"]):
        st.markdown(m["content"])
        if show_flags:  # 검사는 계속 돌고 표시만 끈다
            for flag in st.session_state.flags.get(i, []):
                st.warning(flag, icon="⚠️")

# 응답을 받는 동안에는 입력창을 닫는다.
# 열어두면 스트리밍 중에 들어온 입력이 스크립트를 다시 돌리고, 진행 중이던
# st.write_stream이 중단되어 응답이 화면에만 남고 세션에는 저장되지 않는다.
# (사용자 발화가 두 번 쌓이고 봇 응답이 중간에 잘린 것처럼 보이던 원인)
if st.session_state.get("failed"):
    why, text = st.session_state.pop("failed")
    st.error(why)
    st.info(f"보내신 메시지는 그대로 두었습니다 — {text}")

pending = bool(st.session_state.get("pending"))

# 응답을 기다릴 발화가 실제로 남아 있는지 확인 — 없으면 플래그를 내린다
if pending and not (st.session_state.messages and st.session_state.messages[-1]["role"] == "user"):
    st.session_state.pending = False
    pending = False

if user_input := st.chat_input("메시지를 입력하세요", disabled=pending):
    if len(user_input) > MAX_INPUT_CHARS:
        st.warning(f"한 번에 {MAX_INPUT_CHARS}자까지 보낼 수 있습니다. 나눠서 보내주세요.")
        st.stop()
    if st.session_state.turns_used >= MAX_TURNS:
        st.warning(f"이 세션의 턴 상한({MAX_TURNS})에 도달했습니다. 대화를 초기화하면 이어서 쓸 수 있습니다.")
        st.stop()
    if st.session_state.spent >= SESSION_COST_CAP:
        st.warning(f"이 세션의 사용량 상한(${SESSION_COST_CAP:.2f})에 도달했습니다. 대화를 초기화해 주세요.")
        st.stop()

    st.session_state.messages.append({"role": "user", "content": user_input})
    st.session_state.pending = True
    st.rerun()  # 입력창을 닫은 상태로 다시 그린 뒤에 호출한다

if pending:
    user_input = st.session_state.messages[-1]["content"]
    cs = st.session_state.state

    # 호출이 실패하면 사용자 메시지를 되돌린다. advance()가 이미 phase와 said를
    # 바꿔놓은 뒤이므로 컨트롤러 상태도 같이 되돌려야 한다. 안 그러면 같은 발화를
    # 다시 보낼 때 advance()가 두 번 적용돼 질문 횟수와 said가 중복된다.
    before = copy.deepcopy(cs)

    def undo_turn(msg: str) -> None:
        st.session_state.messages.pop()
        st.session_state.state = before
        st.session_state.pending = False
        # 여기서 st.stop()으로 끝내면 입력창이 비활성 상태 그대로 멈춘다.
        # 오류는 세션에 남겨 두고 다시 그려야 입력창이 열린다.
        st.session_state.failed = (msg, user_input)
        st.rerun()

    # 위기 감지는 컨트롤러 모드에서만 작동한다 (baseline과의 차이를 보여주는 지점)
    if controlled:
        advance(cs, user_input)
        if cs.phase is Phase.SAFETY:
            st.session_state.messages.append({"role": "assistant", "content": SAFETY_REPLY})
            st.session_state.pending = False
            st.rerun()

    if not api_key:
        st.session_state.pending = False
        st.warning("ANTHROPIC_API_KEY를 .env 또는 사이드바에 입력하세요.")
        st.stop()

    system = build_system_prompt(persona, state_block(cs)) if controlled else BASELINE_SYSTEM
    client = ChatClient(api_key=api_key)
    cfg = GenConfig(model=model, max_tokens=int(max_tokens))

    with st.chat_message("assistant"):
        try:
            if use_stream:
                reply = st.write_stream(client.stream(system, st.session_state.messages, cfg))
            else:
                with st.spinner("응답을 받고 있습니다…"):
                    reply = client.complete(system, st.session_state.messages, cfg)
                st.markdown(reply)
        except EmptyReply as e:  # 원인을 그대로 보여준다
            undo_turn(f"{e}")
        except Exception as e:  # noqa: BLE001 — 재실행 예외(BaseException)는 통과시킨다
            kind = "API 오류" if isinstance(e, anthropic.APIError) else "호출 실패"
            undo_turn(f"{kind}: {e}")
        if isinstance(reply, list):  # 조각이 섞여 오면 list로 돌아온다
            reply = "".join(str(x) for x in reply)
        if not reply.strip():
            undo_turn("응답이 중간에 끊겼습니다 (스트리밍). 사이드바에서 스트리밍을 꺼보세요.")
        if client.last_truncated:  # 문장이 끊긴 채로 저장되는 걸 알린다
            st.caption("답변이 Max tokens 상한에서 끊겼습니다. 사이드바에서 상한을 올려주세요.")
        if controlled:
            note_recap_given(cs, reply)  # 정리를 내놓았으면 Phase2R로 올린 뒤 검사한다
        flags = check_reply(reply, cs) if controlled else []
        if show_flags:
            for flag in flags:
                st.warning(flag, icon="⚠️")

    idx = len(st.session_state.messages)
    st.session_state.messages.append({"role": "assistant", "content": reply})
    st.session_state.flags[idx] = flags
    st.session_state.turns_used += 1
    if client.last_usage:
        st.session_state.spent += estimate_cost(model, client.last_usage)
    if controlled:
        note_question_asked(cs, reply)
    st.session_state.pending = False
    st.rerun()
