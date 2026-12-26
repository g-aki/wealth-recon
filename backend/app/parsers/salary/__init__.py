from app.parsers.salary.base import (
    DEFAULT_SALARY_REGISTRY,
    BaseSalaryParser,
    DetectionResult,
    PageContent,
    ParsedSalarySlip,
    SalaryComponent,
    SalaryDocumentContext,
    SalaryDocumentDetector,
    SalaryMetadata,
    SalaryParserRegistry,
    mask_identifier,
    mask_pan,
    to_decimal,
)
from app.parsers.salary.component_mapper import SalaryComponentMapper
from app.parsers.salary.flipkart_v1 import FlipkartV1SalaryParser
from app.parsers.salary.microsoft_india import (
    Microsoft2020SalaryParser,
    Microsoft2023SalaryParser,
)
from app.parsers.salary.validator import (
    SalaryValidator,
    ValidationIssue,
    ValidationReport,
)
from app.parsers.salary.vmware_india import (
    VMware2023MultiPageParser,
    VMware2024Parser,
)

# Register built-in employer format parsers
DEFAULT_SALARY_REGISTRY.register(FlipkartV1SalaryParser())
DEFAULT_SALARY_REGISTRY.register(Microsoft2020SalaryParser())
DEFAULT_SALARY_REGISTRY.register(Microsoft2023SalaryParser())
DEFAULT_SALARY_REGISTRY.register(VMware2023MultiPageParser())
DEFAULT_SALARY_REGISTRY.register(VMware2024Parser())

__all__ = [
    "BaseSalaryParser",
    "DEFAULT_SALARY_REGISTRY",
    "DetectionResult",
    "FlipkartV1SalaryParser",
    "Microsoft2020SalaryParser",
    "Microsoft2023SalaryParser",
    "PageContent",
    "ParsedSalarySlip",
    "SalaryComponent",
    "SalaryComponentMapper",
    "SalaryDocumentContext",
    "SalaryDocumentDetector",
    "SalaryMetadata",
    "SalaryParserRegistry",
    "VMware2023MultiPageParser",
    "VMware2024Parser",
    "mask_identifier",
    "mask_pan",
    "to_decimal",
]
