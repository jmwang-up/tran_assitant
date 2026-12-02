"""Original short exercises for offline language practice, with stable IDs for review."""
from dataclasses import dataclass
from unicodedata import normalize


EXAMS = {
    "cet4": "大学英语四级",
    "cet6": "大学英语六级",
    "kaoyan1": "考研英语（一）",
    "kaoyan2": "考研英语（二）",
    "ielts": "雅思学术类（IELTS Academic）",
    "ielts_general": "雅思培训类（IELTS General Training）",
    "toefl": "托福（TOEFL iBT）",
}


_CET_RESOURCE = "https://cet.neea.edu.cn/html1/folder/16113/1586-1.htm"
_KAOYAN_RESOURCE = "https://yz.chsi.com.cn/kyzx/bkzn/202506/20250618/2293390155.html"
OFFICIAL_RESOURCES = {
    "cet4": _CET_RESOURCE,
    "cet6": _CET_RESOURCE,
    "kaoyan1": _KAOYAN_RESOURCE,
    "kaoyan2": _KAOYAN_RESOURCE,
    "ielts": "https://ielts.org/take-a-test/preparation-resources/sample-test-questions/academic-test",
    "ielts_general": "https://ielts.org/take-a-test/preparation-resources/sample-test-questions/general-training-test",
    "toefl": "https://www.ets.org/toefl/test-takers/ibt/prepare.html",
}

COACHING_FOCUS = {
    "cet4": "用中文讲清这句话的主干，挑一个常用搭配，用这个搭配出一道简短的汉译英练习。",
    "cet6": "找出这句话的限定语、转折或因果线索，说明它如何影响理解，并给一道辨析近义表达的练习。",
    "kaoyan1": "还原这句话的主干和修饰层次，解释一个容易误译的逻辑关系，再给一道英译汉小练习。",
    "kaoyan2": "讲清这句话在语境中传达的信息，指出一个可以灵活翻译的词组，再给一道英译汉小练习。",
    "ielts": "解释这句话中可以用于学术表达的词组，示范保留原意的英文改写，再布置一句改写练习。",
    "ielts_general": "选取这句话中的一个表达，示范它在日常通信中的礼貌用法，再出一句英文书信表达练习。",
    "toefl": "用更直白的英语解释这句话，再示范怎样引用其中一个观点或表达，给一道简短的学术讨论回应练习。",
}


@dataclass(frozen=True)
class Question:
    id: str
    exam: str
    skill: str
    prompt: str
    choices: tuple[str, ...]  # Written exercises have no choices.
    answer: str
    explanation: str


def prompt_key(text: str) -> str:
    """Compare prompts independently of whitespace, case and character width."""
    return " ".join(normalize("NFKC", text).casefold().split())


QUESTIONS = (
    Question(
        "cet4-library", "cet4", "阅读理解",
        "The library used to close at six. Students who worked after class asked for a later closing time. "
        "It now stays open until nine on Tuesdays and Thursdays.\n\nWhy did the library change its hours?",
        ("To give staff two days off.", "To help students with after-class jobs.",
         "To make weekend visits easier.", "To offer a new evening class."),
        "To help students with after-class jobs.",
        "第二句给出原因。worked after class 表示课后有工作，延长开放时间方便这些学生借阅。",
    ),
    Question(
        "cet4-repair", "cet4", "语境词汇",
        "The broken desk can still be fixed. Buying a new one would be an unnecessary ___.",
        ("invitation", "entrance", "expense", "excuse"), "expense",
        "桌子还可以修，所以另买一张会增加一笔不必要的开支。expense 指支出，可与 unnecessary 搭配。",
    ),
    Question(
        "cet4-bus", "cet4", "阅读理解",
        "From Monday, the bus to Green Park will leave from outside the sports hall. "
        "It will follow its usual route after the first stop. Tickets and departure times stay the same."
        "\n\nWhat should a regular passenger check before boarding?",
        ("The new ticket price.", "The new departure point.",
         "The new departure time.", "The new final stop."),
        "The new departure point.",
        "leave from outside the sports hall 说明上车地点变了。最后一句明确说明价格和发车时间维持原样。",
    ),
    Question(
        "cet4-breakfast", "cet4", "汉译英",
        "把这两句连贯地译成英文。\n\n这家小店每天早上六点开门。附近许多上班的人会在这里买早餐。",
        (), "This little shop opens at six every morning. Many people who work nearby buy breakfast here.",
        "先检查时间和地点，再看时态。每天发生的事用一般现在时，opens 需要第三人称单数形式。"
        "people who work nearby 和 people working nearby 都能表达“在附近上班的人”。",
    ),
    Question(
        "cet4-museum", "cet4", "汉译英",
        "把通知译成英文。\n\n为了让更多孩子了解当地历史，这家博物馆每周六为学生免费开放。",
        (), "To help more children learn about local history, the museum offers students free admission every Saturday.",
        "用 To help… 表达目的。free admission 表示免费入场，要保留“为学生”和“每周六”两个限制条件。",
    ),
    Question(
        "cet6-shade", "cet6", "论证阅读",
        "A town planted trees on its busiest shopping street. Sales rose the following summer, "
        "but a new train stop opened there in the same month. The report credits the trees with the entire increase."
        "\n\nWhich detail most directly weakens that conclusion?",
        ("Sales were measured in summer.", "The trees were planted on one street.",
         "The train stop may also have attracted customers.", "Shopkeepers knew about the report."),
        "The train stop may also have attracted customers.",
        "entire 表示把全部增幅归给种树。同期新开的车站提供了另一种解释，削弱了这个单一归因。",
    ),
    Question(
        "cet6-season", "cet6", "语境词汇",
        "The coastal station recorded waves only on calm days. This gap ___ the researchers’ ability "
        "to draw conclusions about storm conditions.",
        ("traces", "limits", "restores", "illustrates"), "limits",
        "只在风平浪静时采样，无法充分说明风暴中的状况。因此缺少样本会限制推断能力，搭配为 limit the ability to do something。",
    ),
    Question(
        "cet6-archive", "cet6", "阅读理解",
        "A digital archive made thousands of letters searchable. Yet letters written in unusual handwriting "
        "appeared less often in search results because the software struggled to recognize them."
        "\n\nWhat is the main implication for someone studying the search results?",
        ("Unusual handwriting was rare at the time.", "The software can identify every writer.",
         "All letters need to be dated again.", "Search results may underrepresent certain letters."),
        "Search results may underrepresent certain letters.",
        "要区分馆藏和检索结果。recognize them 指识别这些字迹，同类信件即使存量很多，也可能较少出现在结果中。",
    ),
    Question(
        "cet6-lantern", "cet6", "汉译英",
        "把这段话译成英文。\n\n过去，制作一盏这样的灯笼需要好几天。尽管一些步骤如今可以用机器完成，"
        "当地工匠仍然坚持手工绘制图案。",
        (), "It used to take several days to make a lantern like this. Although machines can now handle some of the steps, "
            "local craftspeople still paint the patterns by hand.",
        "used to take 交代过去的耗时，although 与 still 一起突出变化中保留的传统。some 和 by hand 分别对应“一些”和“手工”。",
    ),
    Question(
        "cet6-trail", "cet6", "汉译英",
        "译成英文，保留政策目的和适用条件。\n\n为了减少游客对湿地的影响，保护区在候鸟繁殖季节只开放部分步道。",
        (), "To reduce the impact of visitors on the wetland, the reserve opens only some of its trails during the breeding season for migratory birds.",
        "impact of visitors on the wetland 交代影响的来源和对象。only 限定开放的步道数量，during 限定时间。",
    ),
    Question(
        "kaoyan1-metric", "kaoyan1", "论证阅读",
        "When a funder rewards laboratories for the number of papers they publish, dividing one study "
        "into three papers may become attractive. A rising publication count can therefore coexist with "
        "an unchanged volume of research.\n\nWhich assumption does the passage challenge?",
        ("All laboratories receive the same funding.", "Paper counts reliably reflect the amount of research.",
         "Researchers rarely share their results.", "Every study must produce three papers."),
        "Paper counts reliably reflect the amount of research.",
        "therefore 引出衡量指标与实际研究量可能脱节的结论。分成三篇是说明这种可能性的例子，而非对每项研究的要求。",
    ),
    Question(
        "kaoyan1-book", "kaoyan1", "词义推断",
        "The editor called the early reviews a poor guide to the book’s later influence. "
        "Her reservation concerned their timing, not the reviewers’ honesty.\n\nWhat does “reservation” mean here?",
        ("A booking.", "An area of land.", "A doubt about a judgment.", "An official promise."),
        "A doubt about a judgment.",
        "前一句 poor guide 表明编辑有所保留。timing 进一步限定了她质疑的方面，此处 reservation 指疑虑。",
    ),
    Question(
        "kaoyan1-record", "kaoyan1", "长难句理解",
        "What the records preserve is the decision that officials announced, rather than the disagreements "
        "that preceded it.\n\nWhich statement best paraphrases the sentence?",
        ("The records show the outcome more clearly than the earlier debate.",
         "The records describe disagreements after the announcement.",
         "The officials publicly rejected their own decision.",
         "The records list the reasons for every disagreement."),
        "The records show the outcome more clearly than the earlier debate.",
        "What the records preserve 整体作主语。rather than 对照公开决定与此前的分歧；preceded it 表明分歧在决定之前。",
    ),
    Question(
        "kaoyan1-index", "kaoyan1", "英译汉",
        "把下面一句译成通顺的中文。\n\nThe index, which had been designed to track changes within a single city, "
        "told the planners little about differences between cities.",
        (), "这一指数原本用于追踪同一座城市内部的变化，对规划者了解不同城市之间的差异却帮助不大。",
        "先抓主干 The index told the planners little，再处理 which 引出的补充说明。within 和 between 是句意的对照点，little 有否定含义。",
    ),
    Question(
        "kaoyan1-silence", "kaoyan1", "英译汉",
        "翻译时留意否定的范围。\n\nThat few objections were recorded does not necessarily mean "
        "that everyone who attended the meeting agreed with the proposal.",
        (), "记录在案的反对意见很少，这并不一定意味着所有与会者都赞同这项提议。",
        "第一个 that 从句作主语。few objections were recorded 强调留下了什么记录；does not necessarily mean 要译出“不一定”。",
    ),
    Question(
        "kaoyan2-refill", "kaoyan2", "阅读理解",
        "A café gave customers a discount for bringing their own cups. Many liked the idea but forgot their cups. "
        "The café then placed a reminder beside its online ordering button.\n\nWhat problem did the reminder address?",
        ("A lack of interest in discounts.", "A shortage of cups in the café.",
         "The gap between an intention and an everyday action.", "Errors in online prices."),
        "The gap between an intention and an everyday action.",
        "liked the idea 表示意愿已经存在，but forgot 说明困难在执行。提醒帮助顾客在下单时想起带杯。",
    ),
    Question(
        "kaoyan2-repair", "kaoyan2", "词义推断",
        "The repair service was popular, but it could not expand until the company found more trained staff. "
        "Staffing was the main bottleneck.\n\nWhich phrase best explains “bottleneck”?",
        ("The factor holding back growth.", "The most expensive tool.",
         "The first item to be repaired.", "The area with most customers."),
        "The factor holding back growth.",
        "could not expand until… 给出前后条件。服务已有需求，技术人员短缺限制了业务扩张，因此 bottleneck 指制约因素。",
    ),
    Question(
        "kaoyan2-survey", "kaoyan2", "信息判断",
        "After the office introduced flexible start times, 70 of the 100 employees who answered a survey said "
        "their commute felt easier. Another 200 employees did not respond.\n\nWhich claim is supported?",
        ("Most of the 300 employees now travel faster.", "Every employee changed their starting time.",
         "The survey measured actual journey times.", "Most respondents felt their commute was easier."),
        "Most respondents felt their commute was easier.",
        "分母是 100 位答卷者，未答卷者的看法未知。felt 也表明这里记录的是个人感受。",
    ),
    Question(
        "kaoyan2-mail", "kaoyan2", "英译汉",
        "把这段话译成中文。\n\nMaya used to answer every message as soon as it arrived. "
        "When she began checking her inbox at set times, she found it easier to finish one task before starting another.",
        (), "玛雅过去总是一收到消息就回复。她开始定时查收邮件后，发现自己更容易先完成手头的任务，再开始下一项。",
        "used to 表过去的习惯，at set times 指在预先规定的时间。it 是形式宾语，真正觉得更容易的是后面的动作。",
    ),
    Question(
        "kaoyan2-seeds", "kaoyan2", "英译汉",
        "译成中文，留意 each season 和 the others 的含义。\n\nThe growers set some seeds aside for each season. "
        "By exchanging the others with neighbours, they could try new varieties without spending more money.",
        (), "种植者每季都会留下一些种子。他们把剩余的种子拿去与邻居交换，这样就能在不多花钱的情况下尝试新品种。",
        "set aside 是留存。the others 指同一批种子中余下的部分。by 引出做法，without 引出这种做法的好处。",
    ),
    Question(
        "ielts-sensors", "ielts", "信息判断",
        "Researchers placed heat sensors on six roofs in one district. They recorded temperatures every hour in July. "
        "The report does not describe how the roofs were chosen.\n\nStatement: The six roofs were selected at random. "
        "Decide whether the statement agrees with the passage.",
        ("True", "False", "Not Given"), "Not Given",
        "文中说没有描述屋顶的选取方法，因此无法判断选择是否随机。要判为 False，需要有与随机选择矛盾的信息。",
    ),
    Question(
        "ielts-river", "ielts", "段落主旨",
        "Deepening a river channel can carry floodwater out of one town more quickly. "
        "Downstream, however, that extra flow may arrive before water from local streams has drained away."
        "\n\nChoose the best heading for this paragraph.",
        ("How local streams are named", "A local solution with consequences elsewhere",
         "Why deeper channels are always safer", "A method for measuring rainfall"),
        "A local solution with consequences elsewhere",
        "however 把上游受益和下游风险连在一起。合适的标题需要同时涵盖两地的结果。",
    ),
    Question(
        "ielts-cohort", "ielts", "数据比较",
        "In a survey, 48% of first-year students and 32% of final-year students chose the bus. "
        "The groups were different sizes.\n\nWhich comparison is justified?",
        ("Exactly 16 more first-year students chose the bus.", "Both groups had the same number of bus users.",
         "The share choosing the bus was 16 percentage points higher among first-year students.",
         "The first-year group was larger."),
        "The share choosing the bus was 16 percentage points higher among first-year students.",
        "48% 减 32% 得到 16 个百分点。两组人数未知，不能由百分比推出人数差。比较比例差可用 percentage points。",
    ),
    Question(
        "ielts-overview", "ielts", "图表概述",
        "A sample table shows weekday journeys to a campus. In 2015, 60% were by car and 20% by bus. "
        "In 2025, the figures were 40% and 35% respectively.\n\nWrite a two-sentence overview in English. "
        "Describe both trends and compare the gap.",
        (), "Car travel became less common, while the share of journeys by bus increased. "
            "Cars remained the more popular of the two, but their lead narrowed from 40 to 5 percentage points.",
        "核对三个要点：汽车占比下降、公交占比上升、差距缩小。两年的差距分别是 60−20 和 40−35 个百分点。",
    ),
    Question(
        "ielts-position", "ielts", "观点论证",
        "Some people argue that libraries should devote all their space to silent study. "
        "Write two or three sentences in English giving your view and one specific reason.",
        (), "I would reserve some rooms for quiet study and others for group work. "
            "A student rehearsing a presentation needs to speak aloud, while someone revising for an exam may need silence.",
        "先让读者看出你是否赞成 all，再给出能支撑立场的具体情形。可以持不同意见，检查理由能否解释你的选择。",
    ),
    Question(
        "ielts-general-pool", "ielts_general", "生活阅读",
        "The pool is open to members without a booking from 7 to 9 a.m. After 9 a.m., everyone must book a slot. "
        "Guests must be accompanied by a member at all times.\n\nWhich visitor can enter without booking?",
        ("A guest arriving alone at 7:30 a.m.", "A member arriving at 10 a.m.",
         "A member arriving at 8 a.m.", "A guest arriving alone at 11 a.m."),
        "A member arriving at 8 a.m.",
        "判断时同时核对身份和时间。免预约时段是早上七点至九点，而且题中只有八点到达的会员符合条件。",
    ),
    Question(
        "ielts-general-shift", "ielts_general", "工作场景阅读",
        "Staff handbook: To swap a shift, first find a colleague who is available. Then email your supervisor "
        "with both names and the dates involved. A swap takes effect only after you receive written approval."
        "\n\nWhich statement follows the handbook?",
        ("A colleague's agreement makes a swap final.", "Written approval is needed before a swap takes effect.",
         "Only supervisors can propose a swap.", "A phone call can replace the approval email."),
        "Written approval is needed before a swap takes effect.",
        "only after 标明了生效条件。找到可以换班的同事只是第一步，仍要报送姓名、日期并取得书面同意。",
    ),
    Question(
        "ielts-general-register", "ielts_general", "书信语气",
        "A replacement card arrived with your name misspelled. Which opening makes a clear, polite request to the issuing office?",
        ("You always make mistakes with names.", "The card existed, and the office was there.",
         "Hey mate, what's going on with you?", "Could you please correct the spelling of my name on the replacement card?"),
        "Could you please correct the spelling of my name on the replacement card?",
        "给办事机构写信时，要让收信人知道需要处理哪张卡、改什么。Could you please… 把请求说得具体而礼貌。",
    ),
    Question(
        "ielts-general-letter", "ielts_general", "书信表达",
        "You rent a flat. The hallway light outside your door has been out for three days, making the stairs hard to see. "
        "Write the opening of a letter to the building manager. Explain the problem and ask for action.",
        (), "Dear Building Manager,\nThe hallway light outside my flat has been out for three days, "
            "and the stairs are difficult to see after dark. Could you arrange for the light to be repaired?",
        "核对是否交代了地点、持续时间和实际影响，最后提出可执行的维修请求。称呼与语气要适合写给楼宇经理。",
    ),
    Question(
        "ielts-general-friend", "ielts_general", "书信表达",
        "You promised to help a friend move on Saturday morning but must work that morning. "
        "Write a brief message in English explaining the change and suggesting another way to help.",
        (), "Hi Sam,\nI have to work on Saturday morning, so I can't help with the move as planned. "
            "Could I come over in the afternoon to help you unpack?",
        "写给朋友可以使用缩略形式和自然的称呼。交代周六上午有工作，并提出一个具体的替代方案。",
    ),
    Question(
        "toefl-notice", "toefl", "校园阅读",
        "Campus notice: The equipment desk will close at noon on Friday for an inventory check. "
        "Items due that afternoon may be returned on Monday morning without a late fee."
        "\n\nWhat can a student with equipment due Friday afternoon do?",
        ("Keep it until the next inventory check.", "Return it to any classroom.",
         "Cancel the original loan online.", "Bring it back on Monday morning at no extra cost."),
        "Bring it back on Monday morning at no extra cost.",
        "先定位物品原定归还时间 that afternoon，再看延长期限 Monday morning。without a late fee 对应 at no extra cost。",
    ),
    Question(
        "toefl-birds", "toefl", "学术阅读",
        "In one study, birds watched a neighbour visit a feeder with a blue lid. They later tried blue feeders "
        "more often than green ones, even when both held the same food.\n\nWhy does the writer mention the identical food?",
        ("To show that the birds avoided feeders.", "To reduce the likelihood that food differences explained the choice.",
         "To show that all birds prefer green.", "To establish that colour was the only influence on the birds."),
        "To reduce the likelihood that food differences explained the choice.",
        "两组食物相同，有助于排除食物差异这一解释。文章还提到了观察同伴，不能断言颜色是唯一影响。",
    ),
    Question(
        "toefl-room", "toefl", "句子结构",
        "You are writing to a campus coordinator. Which sentence correctly asks about the new meeting place?",
        ("Could you tell me where the group will meet?", "Could you tell me where will the group meet?",
         "Could you tell me the group where will meet?", "Could tell you me where the group will meet?"),
        "Could you tell me where the group will meet?",
        "Could you tell me… 已经是问句，where 引导的间接疑问句内部用陈述语序 the group will meet。",
    ),
    Question(
        "toefl-email", "toefl", "邮件表达",
        "The campus repair workshop meets on Thursday at 3 p.m., when you have a lab class. "
        "Write a short email to the organizer in English. Explain the conflict and ask about another session.",
        (), "Dear Workshop Organizer,\nI would like to attend the repair workshop, but I have a lab class at 3 p.m. "
            "on Thursday. Is there another session I could join?\nThank you,\nAlex",
        "先说明来意和具体时间冲突，再提出对方可以回答的问题。核对是否提到实验课，并询问可参加的其他场次。",
    ),
    Question(
        "toefl-discussion", "toefl", "学术讨论",
        "A class is discussing first-year courses. Lin says that every new student should take a course in public speaking. "
        "In two or three English sentences, respond to Lin and add a reason or an example of your own.",
        (), "I agree with Lin because speaking to a group takes practice. "
            "For example, a student who can explain a lab result to classmates is better prepared to answer questions about it.",
        "可赞同也可质疑。先回应 Lin 的建议，再补充自己的例子，例如公开发言练习在哪项具体学习活动中有用。",
    ),
)
