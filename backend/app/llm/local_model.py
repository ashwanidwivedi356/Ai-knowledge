"""Deterministic, offline stand-in for the LLM.

Used when LLM_PROVIDER=local (automated tests, demos without an API key) and as the
fallback when the LLM API fails. It uses keyword rules and regular expressions, so
it only recognises common phrasings (the ones in sample_data/ and similar). The
OpenAI model generalises far better; this exists so the system degrades
gracefully instead of failing, and so tests exercise the real pipeline end to end.
"""

import re

from app.decision_engine.schemas import (
    CombinedDecision,
    Operator,
    PolicyCategory,
    PolicyCondition,
    PolicySpec,
    TruthValue,
    UserFact,
    ValueType,
)
from app.llm.base import ContextPassage
from app.llm.schemas import FactExtraction, GeneratedAnswer, QuestionAnalysis, QuestionType
from app.rag.text import tokenize

_NUM = r"(\d+(?:\.\d+)?)"
_MONEY = r"(?:inr|rs\.?|usd|\$|₹)?\s*([\d,]+(?:\.\d+)?)"
_ORDINALS = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4,
             "final": 4, "one": 1, "two": 2, "three": 3, "four": 4}
_CATEGORY_RE = re.compile(r"\b((?:[A-Z][a-z]+-)?[A-Z][a-z]+)\s+(Scholarship|Leave)\b")
_CATEGORY_STOPWORDS = {"The", "Any", "Other", "Another", "This", "That", "A", "An", "Each", "Of"}


def _num(text: str) -> float:
    value = float(text.replace(",", ""))
    return int(value) if value.is_integer() else value


def _norm_text(text: str) -> str:
    return re.sub(r"[\s_]+", "-", text.strip().lower())


# --------------------------------------------------------------------------------------------
# Policy patterns: (regex, attribute, attribute description, operator, value_type, value builder)
# --------------------------------------------------------------------------------------------
_POLICY_PATTERNS: list[tuple[re.Pattern, str, str, Operator, ValueType, object]] = [
    (re.compile(r"\byear\s+(\d)\s+or\s+above", re.I), "year_of_study", "current year of study (1-4)",
     Operator.GTE, ValueType.NUMBER, lambda m: int(m.group(1))),
    (re.compile(r"minimum\s+(?:cgpa|gpa)\s+of\s+" + _NUM, re.I), "cgpa", "cumulative GPA on a 10-point scale",
     Operator.GTE, ValueType.NUMBER, lambda m: _num(m.group(1))),
    (re.compile(r"(?:cgpa|gpa)\s+of\s+at\s+least\s+" + _NUM, re.I), "cgpa", "cumulative GPA on a 10-point scale",
     Operator.GTE, ValueType.NUMBER, lambda m: _num(m.group(1))),
    (re.compile(r"cannot\s+be\s+combined\s+with\s+any\s+other\s+scholarship|already\s+receive\s+another\s+"
                r"scholarship\s+are\s+not\s+eligible", re.I), "has_other_scholarship",
     "whether the student already receives another scholarship", Operator.IS_FALSE, ValueType.BOOLEAN,
     lambda m: None),
    (re.compile(r"minimum\s+attendance\s+of\s+" + _NUM + r"\s*%", re.I), "attendance_percent",
     "attendance percentage", Operator.GTE, ValueType.NUMBER, lambda m: _num(m.group(1))),
    (re.compile(r"income\s+must\s+not\s+exceed\s+" + _MONEY, re.I), "family_income",
     "annual family income", Operator.LTE, ValueType.NUMBER, lambda m: _num(m.group(1))),
    (re.compile(r"at\s+least\s+(\d+)\s+months\s+of\s+(?:continuous\s+)?service", re.I), "months_of_service",
     "months of continuous service with the employer", Operator.GTE, ValueType.NUMBER,
     lambda m: int(m.group(1))),
    (re.compile(r"available\s+to\s+(full-time|part-time)\s+employees\s+only", re.I), "employment_type",
     "employment type (full-time / part-time / contract)", Operator.EQ, ValueType.TEXT,
     lambda m: _norm_text(m.group(1))),
    (re.compile(r"maximum\s+of\s+(\d+)\s+weeks", re.I), "requested_weeks", "number of weeks requested",
     Operator.LTE, ValueType.NUMBER, lambda m: int(m.group(1))),
    (re.compile(r"performance\s+rating\s+of\s+at\s+least\s+" + _NUM, re.I), "performance_rating",
     "most recent performance rating (1-5)", Operator.GTE, ValueType.NUMBER, lambda m: _num(m.group(1))),
    (re.compile(r"up\s+to\s+(\d+)\s+days\s+per\s+week", re.I), "remote_days_per_week",
     "remote days requested per week", Operator.LTE, ValueType.NUMBER, lambda m: int(m.group(1))),
]


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\s+-\s+|\s*•\s*|\n+|\s+(?=Step\s*\d+:)", text)
    return [p.strip(" -•") for p in parts if p and len(p.strip(" -•")) > 3]


def _chunk_category(text: str, document_name: str) -> str:
    """The policy option a passage describes: its first named scholarship/leave type, else the
    document's topic (e.g. 'Remote_Work_Policy.pdf' -> 'Remote Work')."""
    for match in _CATEGORY_RE.finditer(text):
        if match.group(1) not in _CATEGORY_STOPWORDS:
            return f"{match.group(1)} {match.group(2)}"
    stem = re.sub(r"[_\-]+", " ", document_name.rsplit(".", 1)[0])
    return re.sub(r"\b(policy|rules|guidelines|handbook)\b", "", stem, flags=re.I).strip().title() or stem


# --------------------------------------------------------------------------------------------
# Fact patterns
# --------------------------------------------------------------------------------------------
def _fact_year(q: str):
    m = re.search(r"\b(first|second|third|fourth|final|1st|2nd|3rd|4th)[- ]year\b", q, re.I)
    if m:
        return _ORDINALS[m.group(1).lower()], m.group(0)
    m = re.search(r"\byear\s+(\d)\b", q, re.I)
    return (int(m.group(1)), m.group(0)) if m else None


def _fact_cgpa(q: str):
    m = re.search(r"\b(?:cgpa|gpa)\b[^0-9.]{0,15}" + _NUM, q, re.I) or re.search(_NUM + r"\s*(?:cgpa|gpa)\b", q, re.I)
    return (_num(m.group(1)), m.group(0)) if m else None


def _fact_other_scholarship(q: str, target: str | None):
    neg = re.search(r"\b(?:no|not\s+(?:receiving|getting)\s+any|don'?t\s+(?:have|receive|get)\s+any)\s+"
                    r"(?:other\s+)?scholarships?\b", q, re.I)
    if neg:
        return False, neg.group(0)
    target_word = (target or "").split(" ")[0].lower()
    for m in re.finditer(r"\b(?:already\s+|currently\s+)?(?:receive|receiving|have|hold|holding|get|getting|on)\s+"
                         r"(?:a|an|the)?\s*([a-z\-]+)\s+scholarship", q, re.I):
        if m.group(1).lower() != target_word:
            return True, m.group(0)
    return None


def _fact_attendance(q: str):
    m = re.search(_NUM + r"\s*%\s*attendance", q, re.I) or re.search(r"attendance[^0-9]{0,15}" + _NUM, q, re.I)
    return (_num(m.group(1)), m.group(0)) if m else None


def _fact_income(q: str):
    m = re.search(r"income[^0-9]{0,30}?([\d,]+(?:\.\d+)?)\s*(lakhs?|lacs?)?", q, re.I)
    if not m:
        return None
    value = _num(m.group(1))
    if m.group(2):
        value = value * 100000
    return value, m.group(0)


def _fact_months_service(q: str):
    m = re.search(r"\b(?:worked|working|been|joined|employed|service)\b[^.?!]{0,30}?(\d+(?:\.\d+)?)\s*(months?|years?)",
                  q, re.I)
    if not m:
        return None
    value = _num(m.group(1)) * (12 if m.group(2).lower().startswith("year") else 1)
    return value, m.group(0)


def _fact_employment(q: str):
    m = re.search(r"\b(full[- ]time|part[- ]time|contract(?:or)?)\b", q, re.I)
    return (_norm_text(m.group(1)).replace("contractor", "contract"), m.group(0)) if m else None


def _fact_weeks(q: str):
    m = re.search(r"(\d+)\s*weeks?\b", q, re.I)
    return (int(m.group(1)), m.group(0)) if m else None


def _fact_rating(q: str):
    m = re.search(r"rating[^0-9]{0,20}(\d(?:\.\d)?)", q, re.I)
    return (_num(m.group(1)), m.group(0)) if m else None


def _fact_remote_days(q: str):
    m = re.search(r"(\d)\s*days?\s*(?:a|per|each)\s*week", q, re.I)
    return (int(m.group(1)), m.group(0)) if m else None


class LocalLanguageModel:
    name = "local-heuristic"

    # ---------------------------------------------------------------- 1. understand
    async def analyze_question(self, question: str) -> QuestionAnalysis:
        q = question.strip()
        ql = q.lower()
        content = tokenize(q)
        personal = re.search(r"\b(i am|i'm|i have|i've|my|i joined|i already|i worked|i receive|i hold)\b", ql)
        target = self._target_category(q)
        categories = [f"{m.group(1).title()} {m.group(2).title()}"
                      for m in re.finditer(r"\b([a-z\-]+)\s+(scholarship|leave)s?\b", ql)
                      if m.group(1) not in {"the", "a", "an", "any", "other", "another", "of"}]
        categories = list(dict.fromkeys(categories))

        if not content or re.fullmatch(r"\s*(hi|hello|hey|thanks|thank you|good (morning|evening))[!. ]*", ql):
            qtype = QuestionType.OUT_OF_SCOPE
        elif re.search(r"\b(compare|comparison|difference|differ|versus|vs\.?)\b", ql):
            qtype = QuestionType.COMPARISON
        elif personal and re.search(r"\b(eligible|eligibility|qualify|entitled|allowed to|can i)\b", ql):
            qtype = QuestionType.ELIGIBILITY_DECISION
        elif re.search(r"^(how (do|can|should|would) i|how to)\b|\b(steps|procedure|process)\b", ql):
            qtype = QuestionType.PROCEDURAL
        elif re.search(r"\b(policy|rule|allowed|permitted|combined|carried|carry|maximum|minimum|can .+ be)\b", ql):
            qtype = QuestionType.POLICY
        else:
            qtype = QuestionType.DIRECT_INFORMATION

        if qtype == QuestionType.COMPARISON and categories:
            sub_questions = [f"What are the rules of the {c}?" for c in categories]
        elif qtype == QuestionType.ELIGIBILITY_DECISION:
            sub_questions = [f"What are the eligibility conditions for {target or 'this'}?"]
        else:
            sub_questions = [q]
        queries = [f"{c} eligibility award conditions" for c in categories]
        if target and qtype == QuestionType.ELIGIBILITY_DECISION:
            queries.append(f"{target} eligibility conditions")
        return QuestionAnalysis(
            question_type=qtype,
            requires_decision=qtype == QuestionType.ELIGIBILITY_DECISION,
            decision_subject=f"{target or 'Eligibility'} eligibility" if qtype == QuestionType.ELIGIBILITY_DECISION
            else None,
            target_category=target,
            sub_questions=sub_questions,
            search_queries=queries[:4],
        )

    @staticmethod
    def _target_category(question: str) -> str | None:
        m = re.search(r"\b(?:for|get|take|apply for|claim|avail|of)\s+(?:the|a|an)?\s*([a-z\-]+)\s+(scholarship|leave)\b",
                      question, re.I)
        if m and m.group(1).lower() not in {"any", "other", "another"}:
            return f"{m.group(1).title()} {m.group(2).title()}"
        m = re.search(r"\b(remote work|work from home)\b", question, re.I)
        return "Remote Work" if m else None

    # ---------------------------------------------------------------- 2. policy -> rules
    async def extract_policy(
        self, question: str, analysis: QuestionAnalysis, passages: list[ContextPassage]
    ) -> PolicySpec:
        conditions: list[PolicyCondition] = []
        categories: dict[str, PolicyCategory] = {}
        seen: set[tuple] = set()
        for passage in passages:
            category = _chunk_category(passage.chunk.text, passage.chunk.document_name)
            for sentence in _sentences(passage.chunk.text):
                for pattern, attribute, attr_desc, op, vtype, build in _POLICY_PATTERNS:
                    match = pattern.search(sentence)
                    if not match:
                        continue
                    value = build(match)
                    key = (category, attribute, op, str(value))
                    if key in seen:
                        continue
                    seen.add(key)
                    if category and category not in categories:
                        categories[category] = PolicyCategory(name=category, source=passage.label)
                    conditions.append(PolicyCondition(
                        id=f"c{len(conditions) + 1}",
                        category=category,
                        attribute=attribute,
                        attribute_description=attr_desc,
                        description=sentence[:200],
                        operator=op,
                        value=value,
                        value_type=vtype,
                        source=passage.label,
                        source_quote=match.group(0),
                    ))
        return PolicySpec(subject=analysis.decision_subject or question[:80],
                          categories=list(categories.values()), conditions=conditions)

    # ---------------------------------------------------------------- 3. question -> facts
    async def extract_facts(self, question: str, conditions: list[PolicyCondition]) -> FactExtraction:
        target = self._target_category(question)
        extractors = {
            "year_of_study": _fact_year,
            "cgpa": _fact_cgpa,
            "has_other_scholarship": lambda q: _fact_other_scholarship(q, target),
            "attendance_percent": _fact_attendance,
            "family_income": _fact_income,
            "months_of_service": _fact_months_service,
            "employment_type": _fact_employment,
            "requested_weeks": _fact_weeks,
            "performance_rating": _fact_rating,
            "remote_days_per_week": _fact_remote_days,
        }
        facts: list[UserFact] = []
        for attribute in dict.fromkeys(c.attribute for c in conditions):
            vtype = next(c.value_type for c in conditions if c.attribute == attribute)
            extractor = extractors.get(attribute)
            found = extractor(question) if extractor else None
            facts.append(UserFact(attribute=attribute, value=found[0] if found else None, value_type=vtype,
                                  evidence=found[1] if found else ""))
        return FactExtraction(facts=facts)

    # ---------------------------------------------------------------- 4. answer
    async def generate_answer(
        self,
        question: str,
        org_name: str,
        passages: list[ContextPassage],
        decision: CombinedDecision | None,
    ) -> GeneratedAnswer:
        if decision is not None and decision.boolean_decisions:
            return self._decision_answer(decision)
        return self._extractive_answer(question, passages)

    @staticmethod
    def _decision_answer(decision: CombinedDecision) -> GeneratedAnswer:
        target = decision.target_category
        relevant = [d for d in decision.boolean_decisions
                    if not target or d.category is None or d.category.lower() == target.lower()]
        label = target or "this request"
        headline = {
            "ELIGIBLE": f"Based on the information you provided, you appear to be eligible for {label}.",
            "NOT_ELIGIBLE": f"Based on the information you provided, you are not eligible for {label}.",
            "INSUFFICIENT_INFORMATION": f"I can't fully determine your eligibility for {label} yet.",
            "NO_APPLICABLE_POLICY": f"The documents do not define checkable conditions for {label}.",
        }[decision.verdict]
        mark = {TruthValue.TRUE: "Met", TruthValue.FALSE: "Not met", TruthValue.UNKNOWN: "Not stated",
                TruthValue.ERROR: "Could not be checked"}
        lines = [headline, ""]
        for d in relevant:
            shown = "" if d.user_value is None else f" (you said: {d.user_value})"
            lines.append(f"- {mark[d.outcome]}: {d.requirement.replace('_', ' ')}{shown}")
        if decision.missing_information:
            lines += ["", "To complete the check, please provide: " + ", ".join(decision.missing_information) + "."]
        return GeneratedAnswer(answerable=decision.verdict != "NO_APPLICABLE_POLICY", answer="\n".join(lines),
                               used_sources=list(dict.fromkeys(d.source for d in relevant)))

    @staticmethod
    def _comparison_answer(question: str, passages: list[ContextPassage]) -> GeneratedAnswer | None:
        """One section per compared option, so neither side of a comparison is dropped."""
        options = list(dict.fromkeys(
            f"{m.group(1).title()} {m.group(2).title()}"
            for m in re.finditer(r"\b([a-z\-]+)\s+(scholarship|leave)s?\b", question, re.I)
            if m.group(1).lower() not in {"the", "a", "an", "any", "other", "another", "of", "and"}))
        if len(options) < 2:
            return None
        rule_words = re.compile(r"\b(award|eligib\w*|must|minimum|maximum|at least|up to|cannot|may|receive|"
                                r"paid|days?|weeks?|inr|usd)\b", re.I)
        sections, used, seen = [], [], set()
        for option in options:
            name = option.lower()
            picked: list[tuple[int, int, int, str]] = []
            for p_idx, passage in enumerate(passages):
                if name not in passage.chunk.text.lower():
                    continue
                for s_idx, sentence in enumerate(_sentences(passage.chunk.text)):
                    if sentence in seen or sentence.endswith(":") or not rule_words.search(sentence):
                        continue
                    lowered = sentence.lower()
                    # Sentences about this option rank first; skip ones centred on another compared option.
                    if any(o.lower() in lowered for o in options if o != option) and name not in lowered:
                        continue
                    picked.append((0 if name in lowered else 1, p_idx, s_idx, sentence))
                    used.append(passage.label)
            best = sorted(picked)[:4]
            if not best:
                sections.append(f"{option}:\n- The documents do not describe this option.")
                continue
            best.sort(key=lambda s: (s[1], s[2]))
            seen.update(s[3] for s in best)
            lines = [s[3] if s[3].endswith((".", "!", "?", ":")) else s[3] + "." for s in best]
            sections.append(f"{option}:\n" + "\n".join(f"- {line}" for line in lines))
        if not used:
            return None
        return GeneratedAnswer(answerable=True, answer="According to the documents:\n\n" + "\n\n".join(sections),
                               used_sources=list(dict.fromkeys(used)))

    @staticmethod
    def _extractive_answer(question: str, passages: list[ContextPassage]) -> GeneratedAnswer:
        q_tokens = set(tokenize(question))
        if not q_tokens or not passages:
            return GeneratedAnswer(answerable=False, answer="", used_sources=[])
        if re.search(r"\b(compare|comparison|difference|differ|versus|vs\.?)\b", question, re.I):
            compared = LocalLanguageModel._comparison_answer(question, passages)
            if compared is not None:
                return compared
        if re.search(r"^\s*how (do|can|should) i\b|\bhow to\b|\bsteps?\b|\bprocedure\b|\bprocess\b", question, re.I):
            # Procedural question: answer with the numbered steps of the most relevant passage that has them.
            for passage in passages:
                sentences = _sentences(passage.chunk.text)
                steps = [s for s in sentences if re.match(r"step\s*\d", s, re.I)]
                if steps and q_tokens & set(tokenize(passage.chunk.text)):
                    trailing = [s for s in sentences[sentences.index(steps[-1]) + 1:][:2]]
                    lines = [s if s.endswith((".", "!", "?")) else s + "." for s in steps + trailing]
                    return GeneratedAnswer(answerable=True,
                                           answer="According to the documents:\n" + "\n".join(f"- {s}" for s in lines),
                                           used_sources=[passage.label])
        # Words naming the topic ("Merit Scholarship") appear in nearly every sentence about it, so they
        # cannot tell sentences apart; the remaining "focus" words ("award amount") say what is asked.
        target = LocalLanguageModel._target_category(question)
        topic = set(tokenize(target)) if target else set()
        focus = q_tokens - topic
        scored: list[tuple[float, float, int, int, str, str]] = []  # (rank, coverage, passage, sentence, text, label)
        for p_idx, passage in enumerate(passages):
            on_topic = bool(topic) and topic <= set(tokenize(passage.chunk.text))
            for s_idx, sentence in enumerate(_sentences(passage.chunk.text)):
                s_tokens = set(tokenize(sentence))
                overlap = len(q_tokens & s_tokens)
                if not overlap:
                    continue
                coverage = overlap / len(q_tokens)
                if topic:
                    focus_hit = len(focus & s_tokens) / len(focus) if focus else 0.0
                    rank = focus_hit + (0.5 if on_topic else 0.0) + 0.1 * coverage
                else:
                    rank = coverage
                scored.append((rank, coverage, p_idx, s_idx, sentence, passage.label))
        # Answerability is judged on plain coverage; ranking only decides which sentences to show.
        if not scored or max(s[1] for s in scored) < 0.34:
            return GeneratedAnswer(answerable=False, answer="", used_sources=[])
        top = max(s[0] for s in scored)
        # Keep only sentences nearly as relevant as the best one, so one shared word doesn't pull in noise.
        best = sorted((s for s in scored if s[0] >= 0.6 * top), key=lambda s: -s[0])[:4]
        best.sort(key=lambda s: (s[2], s[3]))  # keep document order
        lines = [s[4] if s[4].endswith((".", "!", "?", ":")) else s[4] + "." for s in best]
        return GeneratedAnswer(
            answerable=True,
            answer="According to the documents:\n" + "\n".join(f"- {line}" for line in lines),
            used_sources=list(dict.fromkeys(s[5] for s in best)),
        )
