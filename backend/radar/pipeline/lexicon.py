"""Rule lexicons for the deterministic classifier (English and Traditional/Simplified Chinese).

Each rule has a human-readable label so classification rationale can be shown to users.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    label: str
    pattern: re.Pattern[str]
    categories: tuple[str, ...] = ()
    severity: int = 0
    kind: str = "pain"  # pain | demand | feature


def _r(expr: str) -> re.Pattern[str]:
    return re.compile(expr, re.I)


PAIN_RULES: list[Rule] = [
    # Seeking a solution (market demand)
    Rule("詢問是否有現成工具", _r(r"\bis there (a|an|any) (good |simple |free |open[- ]source )?(tool|app|service|library|way|product|software|solution|saas|plugin|extension)\b"), (), 0, "demand"),
    Rule("正在尋找工具", _r(r"\blooking for (a|an|some) (good |simple |free )?(tool|app|service|solution|library|alternative|way)\b"), (), 0, "demand"),
    Rule("詢問推薦", _r(r"\b(does anyone know|anyone know|any recommendations? for|can anyone recommend|what do you (all )?use for)\b"), (), 0, "demand"),
    Rule("願意付費", _r(r"\b(i|we)('d| would) (happily |gladly )?pay (for|good money)\b|\bshut up and take my money\b"), (), 1, "demand"),
    Rule("尋找替代方案", _r(r"\b(alternatives? to|replacement for|switch(ing|ed)? (away )?from)\b"), ("seeking_alternative",), 0, "demand"),
    Rule("中文：詢問是否有工具", _r(r"(有沒有|有没有|有無|有无|求推薦|求推荐|推薦.{0,6}(工具|軟體|软件|服務|服务|app)|請問.{0,8}(工具|軟體|方法))"), (), 0, "demand"),
    Rule("中文：尋找替代方案", _r(r"(替代方案|替代品|取代方案|換掉|换掉)"), ("seeking_alternative",), 0, "demand"),
    # Wishes and feature requests
    Rule("表達希望有解法", _r(r"\b(i wish (there was|there were|someone would|it could|i could)|would love (a|an|to have|if)|why (is there|isn't there|are there) no|why doesn't|it would be (great|nice|helpful|awesome) (if|to))\b"), (), 0, "demand"),
    Rule("明確功能請求", _r(r"\b(feature request|please add|add (an? )?(option|setting|support) (to|for)|support for\b|would like to see)\b"), ("missing_features",), 0, "feature"),
    # Frustration (severity)
    Rule("表達挫折", _r(r"\b(frustrat(ed|ing|ion)|annoy(ed|ing)|infuriating|maddening|drives me (crazy|nuts)|a nightmare|so painful|pain in the|hate (it )?(that|how|when))\b"), (), 1),
    Rule("長期困擾", _r(r"\b(struggl(e|ed|ing) (with|to)|tired of|sick of|fed up|gave up (on|trying))\b"), (), 1),
    Rule("中文：表達困擾", _r(r"(好麻煩|很麻煩|超麻煩|痛苦|困擾|崩潰|受不了|頭痛|头痛|煩死|烦死|卡關|卡关)"), (), 1),
    # Categories
    Rule("重複性人工作業", _r(r"\b(manually|by hand|copy[- ]?past(e|ing)|repetitive|tedious|every (single )?(day|week|month|time)|spreadsheets?|waste[sd]? (hours|time|days)|hours (a|per|every) (day|week))\b"), ("repetitive_work",), 1),
    Rule("中文：重複手動作業", _r(r"(手動|手工|重複|重复|每天都要|每次都要|人工(整理|輸入|输入)|浪費時間|浪费时间)"), ("repetitive_work",), 1),
    Rule("現有產品缺功能", _r(r"\b(doesn't support|does not support|no (way|option) to|lack(s|ing)? (of )?(support|a way|an option|features?)|missing (feature|support)|can'?t (export|import|sync|integrate|share)|not possible to)\b"), ("missing_features",), 0),
    Rule("中文：功能不足", _r(r"(不支援|不支持|沒辦法|没办法|無法|无法|缺少|少了.{0,4}功能)"), ("missing_features",), 0),
    Rule("價格過高", _r(r"\b(too expensive|overpriced|price (hike|increase)|can'?t afford|costs? (too much|a fortune)|pricing is (insane|ridiculous|absurd)|\$\d+\s?(/|per)\s?(mo|month|user|seat))\b"), ("too_expensive",), 1),
    Rule("中文：價格過高", _r(r"(太貴|很貴|太贵|很贵|漲價|涨价|負擔不起|负担不起|收費太高|收费太高)"), ("too_expensive",), 1),
    Rule("流程過於複雜", _r(r"\b(too (complicated|complex)|overly complex|confusing|steep learning curve|hard to (use|set ?up|configure|learn)|bloated|convoluted)\b"), ("too_complex",), 1),
    Rule("中文：太複雜", _r(r"(太複雜|太复杂|很難用|很难用|不好用|難上手|难上手|學習曲線|学习曲线)"), ("too_complex",), 1),
    Rule("需要離線或本機執行", _r(r"\b(offline|without (an )?internet|no internet|air[- ]?gapped|local[- ]first|on[- ]device|runs? locally|self[- ]host(ed|ing)?)\b"), ("offline_support",), 0),
    Rule("中文：離線需求", _r(r"(離線|离线|斷網|断网|本機執行|本地运行|本地端)"), ("offline_support",), 0),
    Rule("資料隱私疑慮", _r(r"\b(privacy|private data|data leak|gdpr|hipaa|don'?t want (my|our) data|send(ing)? (my|our) data to|confidential)\b"), ("privacy",), 0),
    Rule("中文：隱私疑慮", _r(r"(隱私|隐私|個資|个资|資料外洩|数据泄露|機密|机密)"), ("privacy",), 0),
    Rule("在地化不足", _r(r"\b(locali[sz]ation|i18n|translation|(traditional chinese|chinese|japanese|korean|non-english) support|in my (native )?language)\b"), ("localization",), 0),
    Rule("中文：在地化不足", _r(r"(繁體中文|繁中|在地化|本地化|台灣(用戶|使用者|市場))"), ("localization",), 0),
    Rule("特定族群未被服務", _r(r"\b(accessibility|blind|deaf|visually impaired|screen reader|seniors|elderly|non-?profits?|small (businesses|shops|farms)|rural|low[- ]income|people with disabilities)\b"), ("underserved_group",), 0),
    Rule("中文：特定族群", _r(r"(長者|长者|銀髮|银发|身障|視障|视障|偏鄉|偏乡|弱勢|弱势|小店家|小農|小农|清潔隊|清洁队)"), ("underserved_group",), 0),
    Rule("缺少整合", _r(r"\b(integrat(e|ion|es) with|doesn'?t (integrate|talk|connect) (with|to)|no (api|integration)|sync (between|with)|export to|connector for|webhooks?)\b"), ("integration_gap",), 0),
    Rule("中文：缺少整合", _r(r"(串接|整合|同步到|匯出到|导出到|沒有\s?API|没有\s?API)"), ("integration_gap",), 0),
]

FUNDING = _r(r"(\braise[sd]?\b.{0,60}\$\s?\d|\$\s?\d+(\.\d+)?\s?(m|million|b|billion)\b.{0,60}\b(seed|series [a-e]|round|funding|led by)\b|\b(seed|pre-seed|series [a-e]) (round|funding)\b|募資|募资|融資|融资|[A-E]輪|[A-E]轮|種子輪|种子轮|天使輪|天使轮|獲.{0,10}(投資|注資)|完成.{0,10}(募資|融資))")
LAUNCH = _r(r"^(launch hn|show hn)\b|\b(we('re| are) (launching|live)|just launched|introducing|announcing)\b|(正式推出|推出|發表|发布|上線|上线|開賣|开卖)")
PROCUREMENT = _r(r"(政府採購|政府采购|標案|标案|招標|招标|決標|决标|採購案|\btender\b|\brfp\b|request for proposals?|\bprocurement\b)")
TECH_RELEASE = _r(r"\b(release[sd]?|open[- ]?sourc(e|ed|es|ing)|unveil(s|ed)?|launch(es|ed)?)\b.{0,40}\b(model|weights|llm|dataset|benchmark|sdk|framework)\b|\bweights (are )?(now )?available\b|(釋出|开源|開源).{0,10}(模型|權重|权重|資料集|数据集)|(發表|发布).{0,10}(模型|晶片|芯片)")
PRODUCT_UPDATE = _r(r"\b(now supports?|new feature|changelog|release notes|v\d+\.\d+(\.\d+)? (is )?(out|released))\b|(新功能|更新|改版)")
FEATURE_LABEL = _r(r"(feature|enhancement|request|proposal|idea|suggestion)")

TOPICS: dict[str, re.Pattern[str]] = {
    "AI Agents": _r(r"\b(ai agents?|agentic|multi-agent|autonomous agents?|agent framework)\b|(智慧代理|智能体|AI 代理|代理人)"),
    "Edge AI": _r(r"\b(edge ai|edge devices?|edge inference|edge computing|microcontrollers?|tinyml|jetson|raspberry pi)\b|(邊緣運算|边缘计算|邊緣 ?AI)"),
    "On-device AI": _r(r"\b(on[- ]device|runs? locally|local (llm|model|inference)|offline (model|inference|llm)|llama\.cpp|ollama|gguf|mlx)\b|(裝置端|端側|端侧|本機模型)"),
    "Computer Vision": _r(r"\b(computer vision|object detection|image segmentation|yolo\w*|vision model|pose estimation|image recognition)\b|(電腦視覺|计算机视觉|影像辨識|图像识别)"),
    "OCR": _r(r"\b(ocr|text recognition|document (parsing|understanding|extraction)|invoice (scanning|parsing))\b|(文字辨識|文字识别|光學字元)"),
    "Small Language Models": _r(r"\b(small language models?|slms?|tiny (llm|model)|distill(ed|ation)|\d(\.\d)?b (parameter|param) model)\b|(小型語言模型|小模型)"),
    "Multimodal AI": _r(r"\b(multimodal|multi-modal|vision[- ]language|vlms?|image-to-text|text-to-video)\b|(多模態|多模态)"),
    "Private AI": _r(r"\b(private ai|privacy[- ]preserving|self[- ]hosted (llm|ai|model)|on[- ]prem(ise)?|federated learning|confidential computing)\b|(私有化部署|地端)"),
    "Robotics": _r(r"\b(robot(s|ics)?|humanoids?|manipulators?|drones?|autonomous vehicles?)\b|(機器人|机器人|無人機|无人机)"),
    "Physical AI": _r(r"\b(physical ai|embodied (ai|agents?)|world models?|sim2real|robot foundation models?)\b|(具身智慧|具身智能|物理 ?AI)"),
    "Open-source AI": _r(r"\b(open[- ]source (model|llm|ai|weights)|open weights|apache[- ]2\.0 (model|license))\b|(開源模型|开源模型)"),
    "Generative AI": _r(r"\b(generative ai|genai|llms?|large language models?|gpt[- ]?\d|chatbots?|diffusion models?|text-to-image)\b|(生成式|大型語言模型|大模型)"),
    "RAG & Search": _r(r"\b(rag|retrieval[- ]augmented|vector (db|database|search)|semantic search|embeddings?)\b|(檢索增強|向量資料庫)"),
    "Speech & Audio": _r(r"\b(speech recognition|asr|tts|text[- ]to[- ]speech|voice (assistant|cloning|agent)|transcription)\b|(語音|语音|逐字稿)"),
    "Developer Tools": _r(r"\b(developer tools?|devtools?|ide|cli|sdk|ci/cd|code review|debugg(er|ing)|api clients?)\b|(開發者工具|开发者工具)"),
    "Data & Analytics": _r(r"\b(analytics|dashboards?|etl|data pipelines?|business intelligence|bi tools?)\b|(數據分析|数据分析|資料分析)"),
}

INDUSTRIES: dict[str, re.Pattern[str]] = {
    "Healthcare": _r(r"\b(health(care)?|medical|clinic(al|s)?|hospitals?|patients?|doctors?|nurses?|ehr)\b|(醫療|医疗|醫院|医院|病患|病人|護理)"),
    "Finance": _r(r"\b(fintech|bank(ing)?|payments?|invoices?|invoicing|accounting|bookkeeping|tax(es)?|insurance)\b|(金融|銀行|会计|會計|發票|发票|報稅|报税|保險|保险)"),
    "Education": _r(r"\b(education|edtech|students?|teachers?|schools?|universit(y|ies)|courses?|tutoring)\b|(教育|學生|学生|老師|老师|學校|学校)"),
    "Legal": _r(r"\b(legal|law firms?|lawyers?|contracts?|compliance|regulat(ion|ory))\b|(法律|律師|律师|合約|合约|法規|法规)"),
    "E-commerce & Retail": _r(r"\b(e-?commerce|shopify|online stores?|retail(ers)?|merchants?|inventory)\b|(電商|电商|零售|網店|网店|庫存|库存)"),
    "Manufacturing": _r(r"\b(manufactur(ing|ers?)|factor(y|ies)|industrial|supply chain|semiconductors?)\b|(製造|制造|工廠|工厂|供應鏈|供应链|半導體|半导体)"),
    "Government & Public": _r(r"\b(government|public sector|civic|municipal|city council)\b|(政府|公部門|公部门|市府|縣府|县府)"),
    "Agriculture": _r(r"\b(farm(ing|ers?)?|agricultur(e|al)|crops?|livestock)\b|(農業|农业|農民|农民)"),
    "Climate & Energy": _r(r"\b(climate|carbon|emissions|energy|solar|batter(y|ies)|ev charging|grid)\b|(能源|減碳|减碳|碳排|太陽能|太阳能|電池|电池)"),
    "Media & Creators": _r(r"\b(creators?|youtube(rs)?|podcast(s|ers)?|video editing|newsletters?|streamers?)\b|(創作者|创作者|自媒體|自媒体|影音)"),
    "HR & Recruiting": _r(r"\b(hiring|recruit(ing|ers?)|hr|payroll|onboarding employees)\b|(招募|徵才|人資|人资|薪資|薪资)"),
    "Real Estate": _r(r"\b(real estate|property management|landlords?|tenants?|rent(al)?s?)\b|(房地產|房地产|房東|房东|租屋)"),
    "Logistics": _r(r"\b(logistics|shipping|delivery|fleet|warehous(e|ing)|freight)\b|(物流|配送|倉儲|仓储|貨運|货运)"),
    "Security": _r(r"\b(security|vulnerabilit(y|ies)|authentication|malware|phishing|zero[- ]trust)\b|(資安|资安|網路安全|网络安全)"),
    "Productivity": _r(r"\b(productivity|note[- ]taking|notes app|calendars?|email|todo|task management|project management)\b|(生產力|生产力|筆記|笔记|行事曆|待辦)"),
}

AUDIENCE: dict[str, re.Pattern[str]] = {
    "developers": _r(r"\b(developers?|engineers?|programmers?|devs)\b|(工程師|工程师|開發者|开发者)"),
    "small businesses": _r(r"\b(small business(es)?|smbs?|small shops?|solopreneurs?|small teams?)\b|(中小企業|中小企业|小店家|小商家)"),
    "students": _r(r"\b(students?|learners?)\b|(學生|学生)"),
    "teachers": _r(r"\b(teachers?|educators?|instructors?)\b|(老師|老师|教師|教师)"),
    "researchers": _r(r"\b(researchers?|scientists?|academics?)\b|(研究人員|研究员|研究者)"),
    "designers": _r(r"\b(designers?)\b|(設計師|设计师)"),
    "marketers": _r(r"\b(marketers?|marketing teams?|growth teams?)\b|(行銷|营销)"),
    "founders": _r(r"\b(founders?|startups?|indie hackers?)\b|(創辦人|创始人|新創|初创)"),
    "clinicians": _r(r"\b(doctors?|nurses?|clinicians?|physicians?)\b|(醫師|医生|護理師|护士)"),
    "freelancers": _r(r"\b(freelancers?|contractors?|consultants?)\b|(接案|自由工作者)"),
    "parents": _r(r"\b(parents?|families)\b|(家長|家长|父母)"),
    "seniors": _r(r"\b(seniors?|elderly|older adults?)\b|(長者|长者|銀髮|银发|老人)"),
    "enterprises": _r(r"\b(enterprises?|large companies|corporates?)\b|(大型企業|大企业)"),
    "creators": _r(r"\b(creators?|youtubers?|streamers?|writers?)\b|(創作者|创作者)"),
}

TAIWAN = _r(r"\b(taiwan(ese)?|taipei|kaohsiung|taichung|hsinchu)\b|(台灣|臺灣|台北|臺北|高雄|台中|臺中|新竹)")
