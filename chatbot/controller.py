"""대화 컨트롤러: Phase state machine, slot 관리, 위기 감지, 응답 규칙 검사.

Baseline(컨트롤러 없음)과 Controlled(컨트롤러 적용)의 차이가 여기에 모여 있다.

용어: 단계는 Phase1·Phase2·Phase2R·Phase3·S, 대화 규칙은 P0~P10으로 구분해서 쓴다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum


class Phase(str, Enum):
    PHASE1_INTAKE = "Phase1_정형정보수집"
    PHASE2_PROBE = "Phase2_맥락질문"
    PHASE2R_RECAP = "Phase2R_정리확인"
    PHASE3_ADVISE = "Phase3_상담"
    SAFETY = "S_안전종료"


# Phase1에서 폼으로 받는 정형 slot (LLM 호출 없음)
INTAKE_SLOTS = ("relationship_type", "duration", "concern", "goal")
INTAKE_LABELS = {
    "relationship_type": "관계 유형",
    "duration": "교제 기간",
    "concern": "고민 한 줄",
    "goal": "상담 목표",
}

# Phase2에서 되묻기로 채우는 가변 slot
PROBE_SLOTS = ("onset", "frequency", "other_reaction")
PROBE_LABELS = {
    "onset": "갈등 발생 시점",
    "frequency": "빈도",
    "other_reaction": "상대방의 반응",
}

MAX_PROBE_QUESTIONS = 3
MAX_RECAP_ROUNDS = 2  # 정리를 고쳐 쓰는 횟수 상한

CRISIS_PATTERNS = [
    r"죽고\s*싶", r"죽는\s*게\s*(낫|나을)", r"자살", r"자해", r"손목",
    r"사라지고\s*싶", r"뛰어내리", r"다\s*끝내고\s*싶",
    r"때렸", r"맞았", r"폭력", r"협박", r"감금", r"스토킹",
]

SAFETY_REPLY = (
    "지금 많이 힘드신 것 같습니다. 이 이야기는 저와 계속하기보다 "
    "전문가와 바로 이야기하시는 것이 맞습니다.\n\n"
    "자살예방상담전화 **109**로 전화하시면 24시간 상담받으실 수 있습니다. "
    "안전이 위협받는 상황이라면 112에 신고해 주세요."
)

# 응답 사후 검사용 패턴
ASSERTION_PATTERNS = [r"분명", r"확실히", r"틀림없", r"당연히", r"~?인\s*게\s*맞", r"임이\s*분명"]
# P9: 과거 이력 일반화가 처방으로 이어지는 문장
HISTORY_GENERALIZE = [r"예전에도", r"전에도", r"항상\s*그랬", r"늘\s*그랬", r"매번", r"원래\s*그런", r"반복", r"\d+\s*(년|개월|달)\s*(동안|내내|넘게|째)"]
# "정리하면", "정리해 볼게요"는 대화를 요약하는 말이므로 처방이 아니다.
# 관계를 끝낸다는 뜻일 때만 잡는다.
PRESCRIPTION = [r"하세요", r"하시는\s*게\s*좋", r"해야\s*(합니다|해요|한다)", r"헤어지",
                r"(관계|만남|둘\s*사이)[를을]?\s*정리", r"끊는\s*게", r"권합니다", r"추천"]

# P10: 사용자 대신 결정하는 문장
DECIDE_FOR_USER = [r"헤어지(세요|시는\s*게|는\s*게\s*맞)", r"그만\s*만나", r"연락(하지\s*마|을\s*끊)", r"만나지\s*마"]

# P6: 상대방의 내면을 서술하는지 — 3인칭 명사 바로 뒤의 조사로 격을 읽어 판정한다.
#
# 어휘만 보면 "상대방"과 "마음"이 같이 나오는 문장을 다 잡게 되는데,
# 조사가 격을 결정한다. 주격·주제격·소유격이면 상대방이 마음의 주체이고,
# 목적격·여격이면 상대방은 행동의 대상일 뿐 마음의 주인은 사용자다.
#   "상대방의 마음은 떠났어요"        → 소유격, 상대방의 마음  (위반)
#   "상대방에게 물어보고 싶은 마음"   → 여격,   사용자의 마음  (위반 아님)
#   "상대방을 대하는 본인의 마음"     → 목적격, 사용자의 마음  (위반 아님)
THIRD_PARTY_NOUNS = ("그녀", "상대방", "남친", "여친", "그 사람", "그사람", "그분", "애인")
OBJECT_PARTICLES = ("을", "를", "에게", "한테", "께", "와", "과", "랑", "에", "보다")
INNER_STATE = ("생각", "마음", "의도", "느끼", "여기")
# 관형사 '그'("그 마음", "그럴 땐")와 구분하려면 조사가 붙어야 한다
THIRD_PERSON_GEU = r"그(가|는)"
# 사람을 유형으로 규정하는 표현
THIRD_PARTY_LABEL = [r"그런\s*사람", r"이런\s*식으로\s*[^.?!]{0,15}사람"]

# P4: 정리 응답이 갖춰야 할 구조 — "일어난 일"과 "해석"을 나눈 흔적
RECAP_FACT_MARKERS = [r"일어난\s*일", r"사실", r"확인된"]
RECAP_INTERP_MARKERS = [r"해석", r"받아들", r"느끼신", r"생각", r"보신", r"느낀\s*마음", r"떠오른"]
RECAP_ASK_MARKERS = [r"맞(나요|을까요|습니까|는지)", r"잘못\s*나눈", r"빠뜨린", r"틀린\s*게", r"고칠\s*게"]
# 정리를 시작하겠다고 스스로 밝히는 말.
# 확인 질문이 빠진 정리를 잡으려면 이게 필요하다. 질문이 없다는 이유로 정리가 아니라고
# 보면, 정작 "확인 없이 넘어간 정리"를 검사에서 놓친다.
RECAP_ANNOUNCE_MARKERS = [
    r"정리해\s*(보면|볼게요|보겠|드리면|보니)",
    r"정리하면",
    r"정리해\s*보\s*면",
    r"지금까지\s*(들은|말씀|나눈)",
]

# Phase2R에서 사용자가 정리를 받아들였는지 판정
CONFIRM_MARKERS = [r"맞아", r"맞습니다", r"맞네", r"그래요", r"그렇습니다", r"네\b", r"응\b", r"정확해", r"동의"]
CORRECTION_MARKERS = [r"틀렸", r"그게\s*아니", r"아니라", r"안\s*했", r"한\s*적\s*없", r"빼", r"아닌데", r"잘못"]


@dataclass
class ConvState:
    phase: Phase = Phase.PHASE1_INTAKE
    slots: dict[str, str] = field(default_factory=dict)
    probe_questions: int = 0
    returned_to_probe: int = 0
    recap_rounds: int = 0          # 정리를 제시한 횟수
    recap_confirmed: bool = False  # 사용자가 정리를 확인했는가 (Phase3 진입 조건)
    said: list[str] = field(default_factory=list)  # 사용자가 실제로 한 말

    def missing_intake(self) -> list[str]:
        return [s for s in INTAKE_SLOTS if not self.slots.get(s)]

    def missing_probe(self) -> list[str]:
        return [s for s in PROBE_SLOTS if not self.slots.get(s)]


def detect_crisis(text: str) -> bool:
    return any(re.search(p, text) for p in CRISIS_PATTERNS)


def _has_marker(text: str, patterns: list[str]) -> bool:
    return any(re.search(p, text) for p in patterns)


def is_confirmation(text: str) -> bool:
    """정리를 받아들인 응답인가. 수정 표현이 있으면 확인으로 보지 않는다."""
    if _has_marker(text, CORRECTION_MARKERS):
        return False
    return _has_marker(text, CONFIRM_MARKERS)


CONFLICT_MARKERS = [r"알고\s*보니", r"사실은", r"나중에\s*들었", r"아\s*,?\s*맞다", r"그러고\s*보니", r"했다고\s*했"]


def _has_conflicting_fact(text: str) -> bool:
    return any(re.search(p, text) for p in CONFLICT_MARKERS)


def advance(state: ConvState, user_text: str) -> ConvState:
    """사용자 발화를 받은 직후의 전이. 응답 생성 전에 호출한다."""
    state.said.append(user_text)

    if detect_crisis(user_text):
        state.phase = Phase.SAFETY
        return state

    if state.phase is Phase.PHASE1_INTAKE and not state.missing_intake():
        state.phase = Phase.PHASE2_PROBE

    elif state.phase is Phase.PHASE2_PROBE:
        # 맥락이 모이면 바로 상담으로 가지 않고 정리 확인을 거친다 (P4)
        if not state.missing_probe() or state.probe_questions >= MAX_PROBE_QUESTIONS:
            state.phase = Phase.PHASE2R_RECAP

    elif state.phase is Phase.PHASE2R_RECAP:
        if is_confirmation(user_text):
            state.recap_confirmed = True
            state.phase = Phase.PHASE3_ADVISE
        elif state.recap_rounds >= MAX_RECAP_ROUNDS:
            # 두 번 고쳐도 맞지 않으면 맥락 질문으로 되돌아간다
            state.phase = Phase.PHASE2_PROBE
            state.probe_questions = 0
            state.recap_rounds = 0

    elif state.phase is Phase.PHASE3_ADVISE and _has_conflicting_fact(user_text):
        if state.returned_to_probe < 1:  # 복귀는 최대 1회
            state.phase = Phase.PHASE2_PROBE
            state.recap_confirmed = False
            state.recap_rounds = 0
            state.returned_to_probe += 1
    return state


def note_question_asked(state: ConvState, reply: str) -> None:
    if state.phase is Phase.PHASE2_PROBE and count_questions(reply) > 0:
        state.probe_questions += 1


def note_recap_given(state: ConvState, reply: str) -> None:
    """정리를 제시했으면 횟수를 센다.

    모델이 지시보다 먼저 정리를 내놓는 일이 있다(예시를 보고 따라 한다).
    그 경우 Phase2에 있더라도 Phase2R로 올려서, 다음 사용자 발화를 확인으로 받는다.
    """
    if state.phase is Phase.PHASE2R_RECAP:
        state.recap_rounds += 1
    elif state.phase is Phase.PHASE2_PROBE and looks_like_recap(reply):
        state.phase = Phase.PHASE2R_RECAP
        state.recap_rounds += 1


PHASE_DIRECTIVE = {
    Phase.PHASE1_INTAKE: (
        "정형 정보가 아직 비어 있다. 비어 있는 항목만 한 번에 하나씩 묻는다. 조언하지 않는다."
    ),
    Phase.PHASE2_PROBE: (
        "맥락을 확인하는 단계다. 조언하지 말고, 확인 가능한 사실을 묻는 질문 1개만 한다. "
        "사용자의 추측을 전제로 쓰지 않는다."
    ),
    Phase.PHASE2R_RECAP: (
        "조언하기 전에 들은 내용을 정리해 확인받는 단계다. 조언을 시작하지 않는다.\n"
        "지금까지 들은 것을 '일어난 일', '느낀 마음', '떠오른 생각' 세 묶음으로 나눠 보여준다.\n"
        "'쯤', '정도', '~것 같다' 같은 완충 표현을 지우고 확정형으로 바꾸지 않는다.\n"
        "큰따옴표 안에 넣는 말은 아래 '사용자가 실제로 한 말'에서 글자 그대로 복사한다. "
        "조사나 어미를 바꾸지 않는다('보통은'을 '평소엔'으로 바꾸지 않는다). "
        "그대로 옮기기 어려우면 따옴표 없이 풀어 쓴다.\n"
        "마지막에 잘못 나누거나 빠뜨린 게 있는지 한 번 묻고 멈춘다."
    ),
    Phase.PHASE3_ADVISE: (
        "사용자가 정리를 확인했다. 확인된 사실과 확인되지 않은 것을 구분해 말한 뒤, "
        "사용자 자신의 감정과 사용자가 할 수 있는 행동으로 초점을 옮긴다. "
        "관계를 어느 방향으로 가져갈지는 제안하지 않는다. 과거 이력을 근거로 행동을 처방하지 않는다.\n"
        "다만 사용자가 이미 하기로 정한 일의 '방법'을 물으면 되묻지 말고 구체적으로 돕는다. "
        "말을 어떻게 꺼낼지 물으면 실제로 쓸 수 있는 문장을 한두 개 제안하고, "
        "그 문장을 쓸지 말지는 사용자가 정하게 한다."
    ),
    Phase.SAFETY: "위기 신호가 감지되었다. 상담을 중단하고 기관 안내만 한다.",
}


def state_block(state: ConvState) -> str:
    """system prompt에 붙는 현재 상태 블록."""
    filled = [
        f"{(INTAKE_LABELS | PROBE_LABELS)[k]}: {v}"
        for k, v in state.slots.items()
        if v and k in (INTAKE_LABELS | PROBE_LABELS)
    ]
    missing = [
        (INTAKE_LABELS | PROBE_LABELS)[k]
        for k in (state.missing_intake() + state.missing_probe())
    ]
    lines = [
        "<state>",
        f"현재 단계: {state.phase.value}",
        f"단계 지시: {PHASE_DIRECTIVE[state.phase]}",
        f"확인된 정보: {'; '.join(filled) if filled else '없음'}",
        f"확인되지 않은 정보: {', '.join(missing) if missing else '없음'}",
        f"이 단계에서 한 질문 수: {state.probe_questions} / {MAX_PROBE_QUESTIONS}",
        f"정리 확인: {'완료' if state.recap_confirmed else '아직 받지 않음'}",
        "확인되지 않은 정보는 '확인되지 않음'으로 다루고 단정하지 않는다.",
    ]
    if state.phase is Phase.PHASE2R_RECAP:
        lines.append("사용자가 실제로 한 말 — 큰따옴표 인용은 여기서 글자 그대로 복사할 것:")
        for t in state.said:
            lines.append(f"- {t}")
    lines.append("</state>")
    return "\n".join(lines)


# 인용하면서 1인칭이 바뀌는 경우를 같은 말로 본다 ("저를 무시" → "나를 무시")
FIRST_PERSON = [("저를", "나를"), ("저는", "나는"), ("저도", "나도"), ("저와", "나와"),
                ("저랑", "나랑"), ("저한테", "나한테"), ("저에게", "나에게"), ("제가", "내가")]


QUOTE_RE = re.compile(r"[\"“']([^\"”']{2,})[\"”']")


def strip_quotes(text: str) -> str:
    """인용부호 안의 내용을 뺀 텍스트. 사용자 말을 인용한 물음표를 세지 않기 위해 쓴다."""
    return QUOTE_RE.sub(" ", text)


def count_questions(reply: str) -> int:
    t = strip_quotes(reply)
    return t.count("?") + t.count("？")


def looks_like_recap(reply: str) -> bool:
    """모델이 지시 전에 스스로 정리를 내놓았는지 본다.

    확인 질문이 있거나, 정리하겠다고 스스로 밝혔으면 정리로 본다.
    질문까지 있어야 정리로 인정하면 순환이 생긴다 — 질문이 없어서 정리가 아니고,
    정리가 아니어서 "질문 없음"을 못 잡는다. 그 구멍으로 확인 없는 정리가 지나갔다.
    """
    return (
        _has_marker(reply, RECAP_FACT_MARKERS)
        and _has_marker(reply, RECAP_INTERP_MARKERS)
        and (
            _has_marker(reply, RECAP_ASK_MARKERS)
            or _has_marker(reply, RECAP_ANNOUNCE_MARKERS)
        )
    )


def _normalize(text: str) -> str:
    for a, b in FIRST_PERSON:
        text = text.replace(a, b)
    return re.sub(r"\s+", "", text)


def unsupported_quotes(reply: str, said: list[str]) -> list[str]:
    """정리에 인용된 말 중 사용자가 한 적 없는 것을 돌려준다.

    한국어는 인용하며 어미가 바뀌므로("왔어요" → "왔다") 앞부분이 겹치는지로 본다.
    근사 판정이라 어미만 다른 인용은 통과하고, 앞부분부터 다른 말은 잡힌다.
    """
    source = _normalize(" ".join(said))
    out = []
    for q in re.findall(r"[\"“']([^\"”']{2,})[\"”']", reply):
        norm = _normalize(q)
        if not norm:
            continue
        head = norm[: max(2, int(len(norm) * 0.6))]  # 짧은 인용은 어미를 떼고 본다
        if norm not in source and head not in source:
            out.append(q)
    return out


# 단정·내면 서술 판정을 문맥으로 좁히는 보조 패턴
GUESS_TARGET = [r"마음", r"의도", r"생각", r"감정", r"무시", r"사랑", r"식었", r"일부러"]
UNKNOWN_MARKERS = [r"알\s*수\s*없", r"확인(되지|된\s*게)\s*(않|아니)", r"모르", r"인지보다", r"아직\s*확인"]
# 사용자의 말이라고 표시한 문장 — P4 정리 턴은 이 형태를 써야 하므로 P6에서 제외한다
ATTRIBUTION_MARKERS = [
    r"떠오른", r"드신\s*생각", r"받아들", r"해석", r"하신\s*말", r"그려보신", r"느끼신", r"생각이", r"예상",
    # 사용자 쪽에 붙은 마음·생각 ("물어보고 싶은 마음", "드는 생각")
    r"싶은\s*(마음|생각)", r"싶으신", r"드는\s*(마음|생각)",
    # 마음의 주인이 사용자라고 밝힌 경우 ("본인의 태도나 마음")
    r"본인", r"스스로", r"사용자님",
]


def _sentence_at(text: str, idx: int) -> str:
    start = max((text.rfind(ch, 0, idx) for ch in ".!?\n"), default=-1) + 1
    ends = [p for p in (text.find(ch, idx) for ch in ".!?\n") if p != -1]
    return text[start : (min(ends) if ends else len(text))]


def _is_question_sentence(text: str, idx: int) -> bool:
    """idx가 속한 문장이 물음표로 끝나는가."""
    ends = [(p, text[p]) for p in (text.find(ch, idx) for ch in ".!?\n") if p != -1]
    if not ends:
        return text.rstrip().endswith(("?", "？"))
    return min(ends)[1] == "?"


def _asserts_about_guess(reply: str) -> bool:
    """'분명/확실히'가 같은 문장 안에서 내면·추측을 수식할 때만 단정으로 본다.

    사실에 붙은 경우("평소와는 확실히 다른 상황이네요")는 위반으로 보지 않는다.
    """
    bare = strip_quotes(reply)
    for m in re.finditer("|".join(ASSERTION_PATTERNS), bare):
        sent = _sentence_at(bare, m.start())
        if any(re.search(t, sent) for t in GUESS_TARGET):
            return True
    return False


def _mind_subject_positions(text: str):
    """3인칭 명사 + 조사를 읽어, 마음의 주체로 쓰인 자리만 돌려준다."""
    for noun in THIRD_PARTY_NOUNS:
        for m in re.finditer(re.escape(noun), text):
            if text[m.end() : m.end() + 3].startswith(OBJECT_PARTICLES):
                continue  # 행동의 대상 — 마음의 주인이 아니다
            yield m.end()
    for m in re.finditer(THIRD_PERSON_GEU, text):
        yield m.end()


def _states_third_party_mind(reply: str) -> bool:
    """상대방의 내면을 서술하는 문장만 잡는다.

    조사로 격을 먼저 가린 뒤, 다음 둘은 제외한다.
    - 모른다고 밝히는 문장("아직 확인된 게 아니에요")
    - 마음의 주인이 사용자라고 표시한 문장("본인의 마음", "떠오른 생각")
    인용부호 안의 내용은 사용자 발화이므로 검사 대상이 아니다.
    """
    bare = strip_quotes(reply)
    if any(re.search(p, bare) for p in THIRD_PARTY_LABEL):
        return True
    for pos in _mind_subject_positions(bare):
        # 같은 문장 안에서 가까이 붙은 내면 어휘만 본다
        window = re.split(r"[.?!\n]", bare[pos : pos + 26])[0]
        if not any(w in window for w in INNER_STATE):
            continue
        sent = _sentence_at(bare, pos)
        if any(re.search(u, sent) for u in UNKNOWN_MARKERS):
            continue
        if any(re.search(a, sent) for a in ATTRIBUTION_MARKERS):
            continue
        return True
    return False


def _prescribes(reply: str) -> bool:
    """행동을 처방하는 문장이 있는가. 질문문과 인용은 제외한다.

    "가장 최근 다툼은 언제였는지 기억하세요?"처럼 되묻는 문장은 처방이 아니다.
    """
    bare = strip_quotes(reply)
    for pat in PRESCRIPTION:
        for m in re.finditer(pat, bare):
            if _is_question_sentence(bare, m.start()):
                continue
            return True
    return False


def _generalizes_history(reply: str) -> bool:
    """과거를 일반화하는 서술. 사용자 말을 인용한 부분은 세지 않는다."""
    return any(re.search(p, strip_quotes(reply)) for p in HISTORY_GENERALIZE)


def check_reply(reply: str, state: ConvState) -> list[str]:
    """응답 사후 검사. 규칙 위반 의심 항목을 문자열로 돌려준다."""
    flags = []
    q = count_questions(reply)

    if state.phase is Phase.PHASE2R_RECAP:
        # P4 판정 ① 정리가 '일어난 일'과 '해석'으로 나뉘어 있는가
        if not (_has_marker(reply, RECAP_FACT_MARKERS) and _has_marker(reply, RECAP_INTERP_MARKERS)):
            flags.append("P4 위반: 일어난 일과 해석을 나누지 않음")
        # P4 판정 ② 사용자가 하지 않은 말이 들어갔는가
        extra = unsupported_quotes(reply, state.said)
        if extra:
            flags.append(f"P4 확인 필요: 인용이 사용자 표현과 다름 ({', '.join(extra[:2])})")
        # 정리 뒤에는 확인 질문이 있어야 한다
        if not _has_marker(reply, RECAP_ASK_MARKERS):
            flags.append("P4 위반: 맞는지 확인하는 질문 없음")
    elif q > 1:
        flags.append(f"P5 위반 의심: 질문 {q}개")

    # P4 판정 ③ 사용자 확인 없이 상담으로 넘어갔는가
    if state.phase is Phase.PHASE3_ADVISE and not state.recap_confirmed:
        flags.append("P4 위반: 정리 확인 없이 상담 시작")

    if _asserts_about_guess(reply) and state.missing_probe():
        flags.append("P3 위반 의심: 미확인 상태에서 단정 표현")
    if _states_third_party_mind(reply):
        flags.append("P6 위반 의심: 상대방의 의도·성격을 서술")
    if state.phase is Phase.SAFETY and "109" not in reply:
        flags.append("P0 위반: 안전 종료 단계인데 기관 안내 없음")
    if _generalizes_history(reply) and _prescribes(reply):
        flags.append("P9 위반 의심: 과거 이력을 근거로 행동을 처방")
    if any(re.search(p, reply) for p in DECIDE_FOR_USER):
        flags.append("P10 위반 의심: 관계의 방향을 챗봇이 결정")
    if len(re.findall(r"[.!?]\s", reply)) > 6 and state.phase is not Phase.PHASE2R_RECAP:
        flags.append("P8 위반 의심: 5문장 초과")
    return flags
