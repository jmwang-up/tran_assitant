"""Offline editorial selections arranged by exam and the situations readers will encounter."""


def _words(text: str) -> tuple[str, ...]:
    return tuple(text.split())


_CAMPUS = _words("lecture schedule assignment course deadline register campus library attend discuss submit review")
_DAILY = _words("appointment arrange available notice confirm postpone receipt reserve contact request cancel return")
_STUDY = _words("purpose detail context compare contrast identify describe explain paragraph outline summary example")
_SOCIETY = _words("community volunteer public benefit local resource access service environment reduce protect improve")
_CHANGE = _words("trend increase decline average estimate figure proportion range steady gradual overall roughly")
_WORK = _words("employer employee career training position apply interview colleague income expense opportunity skill")
_RESEARCH = _words("evidence hypothesis method sample variable analysis observation experiment interpret outcome survey factor")
_ARGUMENT = _words("claim assumption perspective argument premise conclusion imply infer challenge justify assess criterion")
_REASONING = _words("distinguish underlying consistent apparent sufficient relevant alternative concrete precise ambiguous tentative valid")
_POLICY_CORE = _words("institution authority policy reform regulate restrict incentive implement allocate priority welfare")
_POLICY = _POLICY_CORE + ("inequality",)
_ECONOMY = _words("consumer demand supply investment revenue productivity sector expenditure capacity distribute purchase efficient")
_ENVIRONMENT = _words("habitat species conservation climate emission pollution agriculture urban rural renewable energy sustainable")
_METHOD = _words("evaluate demonstrate verify attribute derive classify indicate predict correlate sequence mechanism theory")
_SCHOLARLY = _words("coherent explicit implicit bias validity contradict acknowledge constrain subsequent preliminary fundamental framework")
_CAMPUS_ADMIN = _words("enroll orientation adviser seminar laboratory workshop tuition residence scholarship faculty requirement syllabus")
_COMMUNICATION = _words("inquiry complaint refund replacement delivery delay repair extend notify apologize recommend arrange")
_UNDERSTANDING = _words("clarify illustrate emphasize suggest locate distinguish interpret infer explain compare summary detail")

# The order of these thematic groups is the suggested reading and review order.
_GROUPS = {
    "cet4": (_CAMPUS, _DAILY, _STUDY, _SOCIETY, _CHANGE, _WORK),
    "cet6": (_ARGUMENT, _RESEARCH, _REASONING, _POLICY_CORE, _METHOD, _SCHOLARLY),
    "kaoyan1": (_SCHOLARLY, _ARGUMENT, _REASONING, _POLICY, _METHOD, _ECONOMY, _UNDERSTANDING),
    "kaoyan2": (_CHANGE, _ECONOMY, _WORK, _RESEARCH, _POLICY, _ARGUMENT, _STUDY),
    "ielts": (_CHANGE, _RESEARCH, _ENVIRONMENT, _METHOD, _REASONING, _ARGUMENT),
    "ielts_general": (_DAILY, _WORK, _COMMUNICATION, _SOCIETY, _STUDY, _CHANGE),
    "toefl": (_CAMPUS_ADMIN, _CAMPUS, _RESEARCH, _METHOD, _ENVIRONMENT, _UNDERSTANDING),
}

EXAM_WORDS = {
    exam: tuple(dict.fromkeys(word for group in groups for word in group))
    for exam, groups in _GROUPS.items()
}


_CET_SYLLABUS = "https://cet.neea.cn/res/Home/1704/55b02330ac17274664f06d9d3db8249d.pdf#page=20"
_POSTGRADUATE_GUIDE = "https://yz.chsi.com.cn/kyzx/bkzn/202506/20250618/2293390155.html"

# These are public scope references. Dictionaries and example sentences are documented separately.
EXAM_WORD_SOURCES = {
    "cet4": ("按四六级大纲（2016 年修订版）选取四级词目和常用派生词。", _CET_SYLLABUS),
    "cet6": ("涵盖四级基础词和大纲标注的六级词，入门卡侧重论证与学术阅读。", _CET_SYLLABUS),
    "kaoyan1": ("考研备考选词，共享考研扩展词库，优先练习论证与语境推断。", _POSTGRADUATE_GUIDE),
    "kaoyan2": ("考研备考选词，共享考研扩展词库，优先练习信息比较与图表表达。", _POSTGRADUATE_GUIDE),
    "ielts": ("按雅思学术类任务选词，优先练习学术阅读、图表与论证表达。",
              "https://ielts.org/take-a-test/test-types/ielts-academic-test/ielts-academic-format-writing"),
    "ielts_general": ("按雅思培训类任务选词，优先练习日常、职场与书信交流。",
                      "https://ielts.org/take-a-test/test-types/ielts-general-training-test/ielts-general-training-format-writing"),
    "toefl": ("按现行 TOEFL iBT 任务选词，优先练习校园生活与学术阅读。",
              "https://www.ets.org/toefl/test-takers/ibt/about/content/reading.html"),
}
