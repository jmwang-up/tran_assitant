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
