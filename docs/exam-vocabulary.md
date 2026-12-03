# 考试词表的范围与来源

资料核对日期为 2026-12-02。词表、释义及例句随桌面版本发布。点击学习页的「选词依据」可在浏览器中打开相应考试资料。学习进度以考试方向和词形保存。

| 考试 | 选词依据与范围 |
| --- | --- |
| 四级、六级 | 教育考试院目前列出的版本为《全国大学英语四、六级考试大纲（2016 年修订版）》。其词表列出基础词形，带星号的条目属于六级，另栏列派生词。四级选用其基础范围，六级也包含四级基础。学习卡配有中文释义；大纲原表提供的是词形。[考试大纲目录](https://cet.neea.edu.cn/xhtml1/folder/16113/1588-1.htm) · [大纲 PDF，第 20 页起](https://cet.neea.cn/res/Home/1704/55b02330ac17274664f06d9d3db8249d.pdf#page=20) |
| 考研英语一、二 | 2027 年考试大纲由教育部教育考试院编写、高等教育出版社出版。研招网对两科的比较说明了共用词汇范围及不同的考查深度。两个方向共享考研标签扩展词，英语一入门侧重论证、推断与研究表达，英语二侧重数据比较、工作与经济语境。2027 年版书目可查，本次以公开考试说明和词典考试标签编选，未对该版附录逐词核对。[英语一书目](https://aijiaocai.com/textbook/details?textbook_id=14893535) · [英语二书目](https://aijiaocai.com/textbook/details?textbook_id=14893537) · [研招网两科说明](https://yz.chsi.com.cn/kyzx/bkzn/202506/20250618/2293390155.html) |
| 雅思学术类、培训类 | 依据 IELTS 的写作任务及词汇运用评分说明。学术类优先图表、变化与议论文表达，培训类优先生活、职场和书信表达。两类共享雅思标签扩展词。官方页面按任务和运用能力说明要求，本项目据此编选备考词汇。[学术类任务说明](https://ielts.org/take-a-test/test-types/ielts-academic-test/ielts-academic-format-writing) · [培训类任务说明](https://ielts.org/take-a-test/test-types/ielts-general-training-test/ielts-general-training-format-writing) |
| 托福 iBT | ETS 于 2026 年 1 月 21 日启用新版考试。阅读部分考查校园日常和学术文本、词形补全及语境理解。入门词优先涵盖校园事务和基础学术表达，扩展词采用托福备考标签。[ETS 阅读说明](https://www.ets.org/toefl/test-takers/ibt/about/content/reading.html) · [ETS 现行考试结构](https://www.ets.org/toefl/institutions/ibt/about/content-structure.html) |

## 0.5.0 实际词量

| 考试词表 | 可学习词数 |
| --- | ---: |
| 大学英语四级 | 4,133 |
| 大学英语六级（含四级词表） | 5,418 |
| 考研英语（一） | 4,805 |
| 考研英语（二） | 4,804 |
| 雅思学术类 | 5,055 |
| 雅思培训类 | 5,055 |
| 托福 iBT | 6,991 |

七个方向合计有 10,821 个不同的词形键。每个方向先学习该考试的精选词，再进入扩展词；196 个精选词配有原创双语例句。两类雅思的总数相同，入门词和学习顺序不同。以上数量是本版可以实际学习的卡片数。

## 四六级核对方法

取官方 PDF 第 21 至 149 页词表的主词列，按行读取星号，将同形词合并并展开表中列示的常见拼写变体。入门卡中的 appointment、assignment、evidence、analysis 等另经同一表的派生词列核对。词典可用的中文释义、拼写合并规则和大纲按词目计数的方式均会影响最终卡片数量。实际可学习的数量显示在各方向的进度栏。

维护者可使用 MuPDF 的 `mutool` 重建核对用的中间词表。下载上文的教育考试院 PDF，运行 `python tools/extract_cet_headwords.py <大纲文件.pdf> .build`。脚本核对原件 SHA-256 和各页行数，生成四级词形、含四级基础的六级词形，以及专名显示大小写表。可选拼写展开、同形词合并，少数非标准缩写或变体只取通用形式。应用发行包直接读取固定词卡，学习者无需安装 MuPDF。

## 词义和离线扩展词

词典采用 ECDICT 的固定版本 `39cfb9672c0906b63569e0453c2e6abfb9ab182a`。四六级通过上面的词形集合匹配释义，考研、雅思、托福的扩展部分分别采用词典的 `ky`、`ielts`、`toefl` 标签。词典标签是编者的备考分类。题型相近的两个考研方向、两类雅思方向各自共享相应扩展词，但入门词和学习进度按方向区分。[词典数据与字段说明](https://github.com/skywind3000/ECDICT/tree/39cfb9672c0906b63569e0453c2e6abfb9ab182a) · [随包授权文件](../src/translation_assistant/data/ECDICT-LICENSE.txt)

入门卡采用原创中英文例句和人工释义。扩展词按词典语料频率排列，保留与学习相关的中文义项，并对常见功能词、专名和部分偏技术义的词条补充学习释义。每个考试内相同词形只出现一次。

在提取目录产生四级、六级词形和大小写对照表后，可以用固定版本的 `ecdict.csv` 重建发布数据：

```sh
python tools/build_exam_vocabulary.py ecdict.csv .build/cet-4-allowed.txt .build/cet-6-allowed.txt src/translation_assistant/data/exam-vocabulary.tsv --cet-display .build/cet-display.tsv
```

上述命令用于更新版本。用户下载安装包后，词表和释义均从程序内的资源读取。

## 离线英美音标（0.5.2）

七个方向共用 10,821 个词形，每个词形都随包保存英式和美式两列音标。打开卡片即可读取。以 lecture 为例，英式为 /ˈlektʃə/，美式为 /ˈlektʃər/。同一口音的常见读法用顿号分开，例如 read 在现在时、过去时分别读 /riːd/、/red/。词卡按词形保存音标，同形多义词的读法没有与每条释义逐一关联。

| 音标来源 | 英式 | 美式 |
| --- | ---: | ---: |
| ipa-dict 地区词表 | 9,960 | 10,345 |
| eSpeak NG 地区发音规则补全 | 751 | 366 |
| 项目校订 | 110 | 110 |

- 地区词表固定在 ipa-dict 提交 `972cd67dd5f96bc5660e28070cde26e3928abcd7`。英式源 ipacards 以 eSpeak 转写为基础，选用英格兰标准口音，常在重读元音前标重音，原表排除了多音词。美式源为基于 CMUdict 的 General American 转写，保留源表提供的变体。[ipa-dict 归属说明](https://github.com/open-dict-data/ipa-dict/tree/972cd67dd5f96bc5660e28070cde26e3928abcd7#credits) · [ipacards 转写说明](https://github.com/leoboiko/ipacards/blob/master/deck_description.md) · [CMUdict](https://github.com/cmusphinx/cmudict)
- 每种口音独立补全缺词，用词卡显示的拼写及大小写输入 eSpeak NG 的 `en-gb` 或 `en-us`。对常见同形词、功能词、缩写和各考试的入门词另行校订，包括 record、us、CD-ROM、résumé。自动转写可能误判低频词的读音，地区和语境也会影响实际发音。[eSpeak NG 1.51](https://github.com/espeak-ng/espeak-ng/tree/1.51) · [校订词形](../tools/exam_ipa_overrides.tsv)
- 合并后的音标表随包按 GPLv3 提供，并保留各上游来源声明；原始 TSV 可直接读取和修改。[来源及许可说明](../src/translation_assistant/data/IPA-NOTICES.txt) · [GPLv3 全文](../src/translation_assistant/data/IPA-GPL-3.0.txt)

维护者可下载固定版本的[英式词表](https://raw.githubusercontent.com/open-dict-data/ipa-dict/972cd67dd5f96bc5660e28070cde26e3928abcd7/data/en_UK.txt)及[美式词表](https://raw.githubusercontent.com/open-dict-data/ipa-dict/972cd67dd5f96bc5660e28070cde26e3928abcd7/data/en_US.txt)，并准备 eSpeak NG 1.51（本次使用 Ubuntu 的 `1.51+dfsg-12build1` 程序和语音数据）。下列命令会核对两个输入的 SHA-256，读取当前考试词表并写出排序后的 TSV。构建工具只在更新数据时使用。

```sh
PYTHONPATH=src python tools/build_exam_pronunciations.py en_UK.txt en_US.txt src/translation_assistant/data/exam-pronunciations.tsv
```

## 离线英美朗读（0.5.3）

每个考试词形都配有英式、美式各一段离线合成音频。词卡优先使用与所选地区匹配的系统英语语音，缺少该口音时播放相应的内置 MP3，并显示语音来源。内置音频使用 eSpeak NG 1.51 的 `en-gb` 和 `en-us` 两个口音，听感带有合成音色。每个口音提供该词的一种读法，多音词按单独读出时的发音播放。[内置资源说明](../src/translation_assistant/data/EXAM-AUDIO-NOTICES.txt)

重建时使用当前 10,821 个不同词形的显示拼写和大小写。构建机使用 Ubuntu 的 eSpeak NG `1.51+dfsg-12build1` 和 LAME `3.100-6build1`。脚本将完整词形作为单独的命令行参数传给合成器，按每分钟 165 词、无句末停顿合成，再编码为 22.05 kHz、24 kbit/s 的单声道 MP3。每个词单独合成。两个 ZIP 按词形排序，成员时间戳固定。[重建脚本](../tools/build_exam_word_audio.py) · [eSpeak NG 1.51](https://github.com/espeak-ng/espeak-ng/tree/1.51) · [LAME 编码器](https://lame.sourceforge.io/about.php)

```sh
PYTHONPATH=src python tools/build_exam_word_audio.py src/translation_assistant/data
```

可用独立命令检查某个发布音频是否读全了单词。以下例子在相同版本的构建工具下应逐字节相等；把 `schedule` 换成 `lecture` 或 `I` 也可核对，ZIP 中单字母 `I` 的键为 `i.mp3`。英式替换成美式时，同时改用 `en-us` 和 `en_US`。

```sh
espeak-ng -v en-gb -b 1 -s 165 -z --stdout -- schedule |
  lame --silent --noreplaygain -m m -b 24 --resample 22.05 -t - - > schedule.mp3
unzip -p src/translation_assistant/data/exam-audio-en_GB.zip schedule.mp3 | cmp - schedule.mp3
```

发布前逐项读取两个 ZIP 的 21,642 个成员，核对词形、CRC 和 MP3 帧头。另外将 I、a、am、us、lecture、schedule、water、résumé、x-ray、yoghurt 和 CD-ROM 的两套音频与独立命令生成的结果逐字节比较。此次校验还发现 0.5.2 批量生成音标时，eSpeak 1.51 会截掉标准输入末行未换行的末尾字母。已补上行末换行并重新生成数据，实际变化为 x-ray 的英式尾音和 yoghurt 的美式尾音两处。
