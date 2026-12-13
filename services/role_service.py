"""
Role & Stakeholder Permission Service.
Course: BBAT104 - Total Quality Management.

Centralizes canonical stakeholder persona resolution, navigation scopes,
and UI capability flags across both the PySide6 Desktop GUI and Flask Web Portal.
"""

from typing import Dict, Any, List


PERSONA_ADMIN = "Library Admin"
PERSONA_CATALOG = "Catalog Manager"
PERSONA_CIRCULATION = "Circulation Staff"
PERSONA_STUDENT = "Student (Kiosk)"
PERSONA_FACULTY = "Faculty Member"


def resolve_persona(current_user: Dict[str, Any] | None) -> str:
    """Resolves a user dictionary into one of the 5 canonical stakeholder personas."""
    user = current_user or {}
    role = str(user.get("role", "")).lower()
    uname = str(user.get("username", "")).lower()

    if "student" in role or "rohit" in uname:
        return PERSONA_STUDENT
    if "faculty" in role or "prof" in uname:
        return PERSONA_FACULTY
    if "circulation" in role or "assistant librarian" in role or "priya" in uname:
        return PERSONA_CIRCULATION
    if "catalog" in role or "library assistant" in role or "rahul" in uname:
        return PERSONA_CATALOG
    return PERSONA_ADMIN


ROLE_CAPABILITIES: Dict[str, Dict[str, Any]] = {
    PERSONA_ADMIN: {
        "web_role": "admin",
        "allowed_web_tabs": ["dashboard", "members", "grn", "zreport", "quality", "staff", "payroll"],
        "default_web_tab": "dashboard",
        "can_manage_catalog": False,
        "can_issue_return": False,
        "can_manage_members": True,
        "can_manage_payroll": True,
        "can_export_audit": True,
        "member_action_mode": "admin_top_bar",
    },
    PERSONA_CATALOG: {
        "web_role": "catalog",
        "allowed_web_tabs": ["catalog", "grn"],
        "default_web_tab": "catalog",
        "can_manage_catalog": True,
        "can_issue_return": True,
        "can_manage_members": False,
        "can_manage_payroll": False,
        "can_export_audit": False,
    },
    PERSONA_CIRCULATION: {
        "web_role": "circulation",
        "allowed_web_tabs": ["circulation", "catalog", "members", "dashboard"],
        "default_web_tab": "circulation",
        "can_manage_catalog": False,
        "can_issue_return": False,  # Returns & overdue fine settlement only in uncluttered desk view
        "can_return_books": True,
        "can_manage_members": True,
        "can_manage_payroll": False,
        "can_export_audit": False,
        "member_action_mode": "merged_menu",
    },
    PERSONA_STUDENT: {
        "web_role": "student",
        "allowed_web_tabs": ["kiosk"],
        "default_web_tab": "kiosk",
        "can_manage_catalog": False,
        "can_issue_return": False,
        "can_manage_members": False,
        "can_manage_payroll": False,
        "can_export_audit": False,
    },
    PERSONA_FACULTY: {
        "web_role": "faculty",
        "allowed_web_tabs": ["faculty"],
        "default_web_tab": "faculty",
        "can_manage_catalog": False,
        "can_issue_return": False,
        "can_manage_members": False,
        "can_manage_payroll": False,
        "can_export_audit": False,
    },
}


# Subject mapping for faculty departments so faculty dashboards filter relevant curriculum books
DEPARTMENT_SUBJECT_MAP: Dict[str, List[str]] = {
    "CSE": ["Computer Science", "Artificial Intelligence", "Mathematics"],
    "Computer Science": ["Computer Science", "Artificial Intelligence", "Mathematics"],
    "ECE": ["Electronics", "Mathematics", "Science"],
    "Electronics": ["Electronics", "Mathematics", "Science"],
    "ME": ["Mechanical Engineering", "Mathematics", "Science"],
    "Mechanical Engineering": ["Mechanical Engineering", "Mathematics", "Science"],
    "CV": ["Civil Engineering", "Mathematics", "Science"],
    "Civil Engineering": ["Civil Engineering", "Mathematics", "Science"],
    "MBA": ["Management", "Mathematics"],
    "Management": ["Management", "Mathematics"],
    "Science": ["Science", "Mathematics"],
    "Mathematics": ["Mathematics", "Science"],
}


def get_faculty_subjects(department: str | None) -> List[str]:
    """Returns curated library categories associated with a faculty member's department."""
    dept = (department or "").strip()
    if dept in DEPARTMENT_SUBJECT_MAP:
        return list(DEPARTMENT_SUBJECT_MAP[dept])
    # Fallback substring match
    for key, subjects in DEPARTMENT_SUBJECT_MAP.items():
        if key.lower() in dept.lower() or dept.lower() in key.lower():
            return list(subjects)
    return ["Mechanical Engineering", "Computer Science"]


def get_role_capabilities(persona_or_user: Any) -> Dict[str, Any]:
    """Returns capability flags for a persona name or user dict."""
    if isinstance(persona_or_user, dict):
        persona = resolve_persona(persona_or_user)
    else:
        persona = str(persona_or_user or PERSONA_ADMIN)
    return ROLE_CAPABILITIES.get(persona, ROLE_CAPABILITIES[PERSONA_ADMIN])
