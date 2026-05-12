"""
医疗内容校验器：检测上传文件是否为医疗健康相关文档。
- 关键词匹配（快速过滤）
- LLM 二次验证（边界情况）
"""
import re
import os
from typing import Optional
from models.factory import chat_model
from langchain_core.prompts import PromptTemplate

# ──────────────────────────────────────────
# 医疗健康关键词库
# ──────────────────────────────────────────

MEDICAL_KEYWORDS = [
    # 疾病与症状
    "高血压", "糖尿病", "感冒", "发烧", "发热", "咳嗽", "头痛", "头晕",
    "癌症", "肿瘤", "心脏病", "冠心病", "中风", "脑梗", "心梗",
    "肺炎", "结核", "肝炎", "肾炎", "哮喘", "过敏", "湿疹",
    "抑郁症", "焦虑", "失眠", "痛风", "关节炎", "腰椎", "颈椎",
    "腹泻", "便秘", "胃痛", "溃疡", "感染", "炎症", "肿瘤",
    "骨折", "损伤", "疼痛", "水肿", "出血", "休克", "昏迷",
    "症状", "并发症", "后遗症", "遗传病", "慢性病", "传染病",

    # 药品与治疗
    "阿司匹林", "抗生素", "中药", "处方药", "OTC", "用药",
    "剂量", "副作用", "禁忌", "服药", "注射", "输液",
    "手术", "化疗", "放疗", "理疗", "康复", "护理",
    "疫苗", "免疫", "预防", "治疗", "诊断", "检查",

    # 医疗专业术语
    "血压", "血糖", "血脂", "心率", "体温", "血常规",
    "CT", "MRI", "X光", "B超", "心电图", "内窥镜",
    "白细胞", "红细胞", "血小板", "血红蛋白", "胆固醇",
    "肝功能", "肾功能", "甲状腺", "胰岛素", "皮质醇",
    "基因", "DNA", "RNA", "抗体", "抗原", "病原体",
    "病毒", "细菌", "真菌", "寄生虫", "感染源",

    # 身体部位与系统
    "心脏", "肝脏", "胃", "肺", "肾", "脾", "胆",
    "肠道", "血管", "神经", "骨骼", "肌肉", "皮肤",
    "呼吸道", "消化道", "泌尿", "生殖", "内分泌", "免疫",

    # 健康与营养
    "饮食", "运动", "营养", "维生素", "矿物质", "蛋白质",
    "卡路里", "减肥", "增肌", "养生", "保健", "体检",
    "睡眠", "作息", "疲劳", "压力", "心理健康",

    # 医疗场景
    "医院", "医生", "护士", "诊所", "急诊", "门诊",
    "住院", "病历", "处方", "医保", "挂号", "科室",
    "手术室", "ICU", "病房", " pharmacy", "药房",
    "执业医师", "医疗建议", "科普", "急救", "救护车",
]

# 非医疗内容的典型关键词（快速排除）
NON_MEDICAL_KEYWORDS = [
    "编程", "代码", "软件", "程序员", "计算机", "算法",
    "股票", "基金", "理财", "投资", "金融",
    "汽车", "驾照", "交通", "违章",
    "游戏", "动漫", "电影", "音乐",
    "法律", "合同", "诉讼", "律师",
    "教育", "考试", "课程", "老师",
    "建筑", "工程", "设计", "装修",
    "政治", "新闻", "社会", "娱乐",
    "美食", "菜谱", "旅游", "酒店",
]


def is_medical_by_keywords(text: str, threshold: float = 0.02) -> bool:
    """基于关键词快速判断内容是否与医疗相关。

    Args:
        text: 待检测文本
        threshold: 医疗关键词命中比例阈值（默认 2%）

    Returns:
        True 表示可能是医疗内容
    """
    if not text or not text.strip():
        return False

    text_lower = text.lower()
    total_chars = len(text)
    hit_count = 0

    for kw in MEDICAL_KEYWORDS:
        # 支持大小写不敏感匹配
        count = len(re.findall(re.escape(kw), text_lower))
        hit_count += count

    # 非医疗关键词扣分
    non_medical_hits = 0
    for kw in NON_MEDICAL_KEYWORDS:
        count = len(re.findall(re.escape(kw), text_lower))
        non_medical_hits += count

    # 医疗关键词命中率
    hit_ratio = hit_count / max(total_chars, 1)

    # 如果非医疗关键词更多，降低判断
    if non_medical_hits > hit_count * 2:
        return False

    return hit_ratio >= threshold


# ──────────────────────────────────────────
# LLM 二次验证
# ──────────────────────────────────────────

MEDICAL_VALIDATION_PROMPT = """你是一个内容审核专家。请判断以下文本内容是否与「医疗健康」相关。

医疗健康的范围包括：疾病症状、药品说明、治疗护理、健康养生、医学知识、营养饮食、运动康复等。

请只回答 "是" 或 "否"，不要输出任何其他内容。

文本内容：
{content}

这属于医疗健康相关内容吗？"""

_validation_chain = None


def _get_validation_chain():
    """懒加载 LLM 验证链"""
    global _validation_chain
    if _validation_chain is None:
        prompt = PromptTemplate.from_template(MEDICAL_VALIDATION_PROMPT)
        _validation_chain = prompt | chat_model
    return _validation_chain


def is_medical_by_llm(text: str, sample_length: int = 2000) -> bool:
    """使用 LLM 判断内容是否与医疗相关（适用于边界情况）。

    Args:
        text: 待检测文本
        sample_length: 抽样长度（取前 N 字符，节省 token）

    Returns:
        True 表示医疗相关内容
    """
    try:
        # 抽样：取前 sample_length 字符
        sample = text[:sample_length].strip()
        if not sample:
            return False

        chain = _get_validation_chain()
        result = chain.invoke({"content": sample})

        # 解析结果
        answer = ""
        if hasattr(result, "content"):
            answer = result.content.strip()
        elif isinstance(result, dict):
            answer = result.get("content", "").strip()
        else:
            answer = str(result).strip()

        return answer == "是"
    except Exception as e:
        print(f"[医疗校验] LLM 验证失败: {e}，默认通过")
        return True  # 验证失败时默认通过，避免阻塞


def validate_medical_content(
    text: str,
    filename: str = "",
    use_llm: bool = False,
    keyword_threshold: float = 0.02,
) -> dict:
    """综合校验内容是否为医疗健康相关。

    Args:
        text: 文本内容
        filename: 文件名（辅助判断）
        use_llm: 是否启用 LLM 二次验证
        keyword_threshold: 关键词阈值

    Returns:
        dict: {"is_medical": bool, "reason": str, "score": float}
    """
    # 1. 文件名辅助判断
    name_hint = 0
    if filename:
        name_lower = filename.lower()
        medical_name_kw = ["医疗", "健康", "医药", "药物", "疾病", "病理",
                          "临床", "护理", "营养", "保健", "养生", "病历",
                          "指南", "共识", "专家", "治疗", "手术", "康复",
                          "medic", "health", "hospital", "doctor", "drug",
                          "patient", "therapy", "clinic", "disease"]
        for kw in medical_name_kw:
            if kw in name_lower:
                name_hint += 1

    # 2. 关键词匹配
    keyword_result = is_medical_by_keywords(text, keyword_threshold)

    # 3. 计算综合分数
    keyword_hits = sum(1 for kw in MEDICAL_KEYWORDS if kw.lower() in text.lower())
    non_medical_hits = sum(1 for kw in NON_MEDICAL_KEYWORDS if kw.lower() in text.lower())
    total_chars = len(text)

    # 评分：关键词命中率 - 非关键词干扰
    score = (keyword_hits / max(total_chars, 1)) * 100
    penalty = (non_medical_hits / max(total_chars, 1)) * 100
    final_score = max(0, score - penalty * 2)

    # 如果有文件名提示，加分
    if name_hint > 0:
        final_score += name_hint * 2

    # 4. 决策逻辑
    if keyword_result and final_score >= 1.0:
        return {"is_medical": True, "reason": "关键词匹配通过", "score": round(final_score, 2)}

    if final_score >= 0.5:
        # 边界情况：用 LLM 验证
        if use_llm:
            llm_result = is_medical_by_llm(text)
            return {
                "is_medical": llm_result,
                "reason": "LLM 验证" if llm_result else "LLM 判定为非医疗内容",
                "score": round(final_score, 2),
            }
        # 未启用 LLM 时，保守通过
        return {"is_medical": True, "reason": "边界内容（关键词较少但未排除）", "score": round(final_score, 2)}

    return {"is_medical": False, "reason": "未检测到足够的医疗关键词", "score": round(final_score, 2)}
