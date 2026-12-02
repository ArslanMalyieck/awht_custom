import frappe


@frappe.whitelist()
def get_items(start, page_length, price_list, item_group, pos_profile, search_term="", **kwargs):
    from erpnext.selling.page.point_of_sale.point_of_sale import get_items as core_get_items

    result = core_get_items(start, page_length, price_list, item_group, pos_profile, search_term)
    if _can_see_head_office_items():
        return result

    items = result.get("items") if isinstance(result, dict) else result
    if not items:
        return result

    item_codes = [row.get("item_code") for row in items if row.get("item_code")]
    if not item_codes:
        return result

    blocked = set(
        frappe.get_all(
            "Item",
            filters={
                "name": ["in", item_codes],
                "custom_is_head_office_only": 1,
            },
            pluck="name",
        )
    )
    filtered = [row for row in items if row.get("item_code") not in blocked]
    if isinstance(result, dict):
        return {**result, "items": filtered}
    return filtered


def _can_see_head_office_items():
    branches = frappe.get_all(
        "User Permission",
        filters={"user": frappe.session.user, "allow": "Branch"},
        pluck="for_value",
    )
    return any(_normalize(branch) in ("headoffice", "head-office") for branch in branches)


def _normalize(value):
    return (value or "").lower().replace(" ", "")
