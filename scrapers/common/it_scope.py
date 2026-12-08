"""Classify Vietnamese and English job titles using technical roles and source categories."""

import re
import unicodedata

TECH = re.compile(
    r"\b(it|ict|cntt|developer|programmer|devops|devsecops|sre|sdet|sysadmin|dba|"
    r"cybersecurity|infosec|soc|pentester|sap|erp|crm|iot|firmware|embedded|"
    r"backend|frontend|fullstack|software|cloud|helpdesk|networking|database|blockchain|"
    r"ux|ui|ai|mlops|fintech|agile|scrum|salesforce|servicenow|odoo|abap|flutter|"
    r"java|javascript|python|golang|dotnet|android|ios|unity|kubernetes|linux)\b|"
    r"front[ -]end|back[ -]end|full[ -]stack|help[ -]desk|cong nghe thong tin|"
    r"phan mem|lap trinh|an (?:ninh|toan) (?:mang|thong tin)|bao mat|kiem thu|"
    r"du lieu|quan tri (?:mang|he thong)|chuyen doi so|tri tue nhan tao|hoc may|"
    r"phan tich nghiep vu|thiet ke vi mach|mang may tinh|phan cung|"
    r"lap trinh nhung|he thong nhung|tin hoc|"
    r"site reliability|machine learning|deep learning|computer vision|computer science|"
    r"data (?:engineer|analy|scien|architect|governance|platform)|"
    r"business (?:analyst|intelligence)|systems? (?:engineer|administrator|analyst)|"
    r"(?:network|platform|infrastructure|security|automation test|hardware|asic|fpga)"
    r" (?:engineer|architect|admin|specialist|operations)|"
    r"product owner|solution[s]? architect|game (?:design|program|develop)|"
    r"\b(?:qa automation|software tester|tester|technical writer|technical support)\b",
    re.I,
)
UNRELATED = re.compile(
    r"\b(?:accountant|livestream|cnc|cashier|bartender|receptionist)\b|"
    r"van hanh may|ke toan|cua hang|hanh chinh|bat dong san|"
    r"(?:civil|mechanical|chemical|construction) engineer|"
    r"\b(?:security guard|bao ve|graphic designer)\b",
    re.I,
)
IT_BOARD_ROLE = re.compile(
    r"\b(?:qa|qc|ba|po|cto|cio|designer|architect|engineer|analyst|product manager|"
    r"project manager|technical lead|delivery manager|consultant|technical presales)\b",
    re.I,
)


def fold(value: str) -> str:
    return "".join(
        char
        for char in unicodedata.normalize("NFKD", value.casefold().replace("đ", "d"))
        if not unicodedata.combining(char)
    )


def is_it_role(title: str, *, category: bool = False, specialist_board: bool = False) -> bool:
    normalized = fold(title)
    return bool(
        TECH.search(normalized)
        or (
            not UNRELATED.search(normalized)
            and (category or (specialist_board and IT_BOARD_ROLE.search(normalized)))
        )
    )
