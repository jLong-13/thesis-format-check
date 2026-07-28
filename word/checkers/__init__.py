# checkers - 各章节排版检查器
from .cover import CoverChecker
from .declaration import DeclarationChecker
from .cn_abstract import CNAbstractChecker
from .en_abstract import ENAbstractChecker
from .toc import TOCChecker
from .heading import HeadingChecker
from .body import BodyChecker
from .conclusion import ConclusionChecker
from .references import ReferencesChecker
from .acknowledgements import AcknowledgementsChecker
from .caption import CaptionChecker

# 检查器注册表：SectionType → Checker 类
from core.models import SectionType

CHECKER_REGISTRY = {
    SectionType.COVER: CoverChecker,
    SectionType.DECLARATION: DeclarationChecker,
    SectionType.CN_ABSTRACT: CNAbstractChecker,
    SectionType.EN_ABSTRACT: ENAbstractChecker,
    SectionType.TOC: TOCChecker,
    SectionType.MAIN_TITLE: HeadingChecker,
    SectionType.SUB_TITLE: HeadingChecker,
    SectionType.CAPTION: CaptionChecker,
    SectionType.BODY: BodyChecker,
    SectionType.CONCLUSION: ConclusionChecker,
    SectionType.REFERENCES: ReferencesChecker,
    SectionType.ACKNOWLEDGEMENTS: AcknowledgementsChecker,
}


def get_checker(section_type: SectionType):
    """根据章节类型获取对应的检查器实例。"""
    checker_cls = CHECKER_REGISTRY.get(section_type)
    if checker_cls:
        return checker_cls()
    return None
