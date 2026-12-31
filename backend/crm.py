import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from playwright.async_api import Locator, Page

CursorCallback = Callable[..., Awaitable[None]]

SECTIONS: dict[str, str] = {
    "home": "#Home",
    "accounts": "#Account",
    "contacts": "#Contact",
    "leads": "#Lead",
    "opportunities": "#Opportunity",
    "emails": "#Email",
    "calendar": "#Calendar",
    "meetings": "#Meeting",
    "calls": "#Call",
    "tasks": "#Task",
    "cases": "#Case",
}

TEXT_FIELDS: dict[str, str] = {
    "name": 'input[data-name="name"]',
    "date_start": 'input[data-name="dateStart"]',
    "time_start": 'input[data-name="dateStart-time"]',
    "date_end": 'input[data-name="dateEnd"]',
    "time_end": 'input[data-name="dateEnd-time"]',
    "description": 'textarea[data-name="description"]',
}

SELECTIZE_FIELDS: dict[str, str] = {
    "status": '.field[data-name="status"] .selectize-control',
    "duration": '.field[data-name="duration"] .selectize-control',
    "parent_type": '.field[data-name="parent"] .selectize-control',
}

SINGLE_PICKERS: dict[str, tuple[str, str]] = {
    "parent_name": ("parent", 'input[data-name="parentName"]'),
    "assigned_user": ("assignedUser", 'input[data-name="assignedUserName"]'),
}

MULTI_PICKERS: dict[str, str] = {
    "teams": "teams",
    "attendees_users": "users",
    "attendees_contacts": "contacts",
    "attendees_leads": "leads",
}

REMOVE_MULTI_PICKERS: dict[str, str] = {
    "remove_teams": "teams",
    "remove_attendees_users": "users",
    "remove_attendees_contacts": "contacts",
    "remove_attendees_leads": "leads",
}

LIST_PICKER_MAP: dict[str, str] = {
    "users": "users",
    "contacts": "contacts",
    "leads": "leads",
    "teams": "teams",
}


async def _point_at(
    locator: Locator, on_cursor: CursorCallback | None
) -> None:
    if not on_cursor:
        return
    await locator.scroll_into_view_if_needed()
    box = await locator.bounding_box()
    if not box:
        return
    x = box["x"] + box["width"] / 2
    y = box["y"] + box["height"] / 2
    await on_cursor(x, y, True, False)
    await asyncio.sleep(0.22)
    await on_cursor(x, y, True, True)
    await asyncio.sleep(0.08)


async def _dismiss_leave_modal(
    page: Page, accept: bool, on_cursor: CursorCallback | None = None
) -> bool:
    modal = (
        page.locator(".modal.in, .modal.show")
        .filter(has_text="Are you sure you want to leave")
        .first
    )
    if await modal.count() == 0 or not await modal.is_visible():
        return False
    btn_name = "Yes" if accept else "Cancel"
    btn = modal.get_by_role("button", name=btn_name)
    await _point_at(btn, on_cursor)
    await btn.click()
    await modal.wait_for(state="hidden", timeout=5000)
    return True


async def _wait_for_hash(
    page: Page,
    target_hash: str,
    discard_unsaved: bool = False,
    on_cursor: CursorCallback | None = None,
) -> dict[str, Any]:
    await page.evaluate(f"window.location.hash = '{target_hash}'")
    await page.wait_for_timeout(450)

    had_confirm = await _dismiss_leave_modal(
        page, accept=discard_unsaved, on_cursor=on_cursor
    )
    if had_confirm and not discard_unsaved:
        return {"navigated": False, "reason": "unsaved_form_confirm"}

    await page.wait_for_timeout(300)
    return {"navigated": True}


async def _close_modal(
    modal: Locator, on_cursor: CursorCallback | None = None
) -> None:
    cancel_btn = modal.locator('button[data-name="cancel"], button.close').first
    if await cancel_btn.is_visible():
        await _point_at(cancel_btn, on_cursor)
        await cancel_btn.click()
        await modal.wait_for(state="hidden", timeout=5000)


async def _close_any_open_modals(
    page: Page, on_cursor: CursorCallback | None = None
) -> None:
    await _dismiss_leave_modal(page, accept=False, on_cursor=on_cursor)
    modals = page.locator(".modal.in, .modal.show")
    while await modals.count() > 0:
        last = modals.last
        if not await last.is_visible():
            break
        await _close_modal(last, on_cursor=on_cursor)


async def _open_picker_modal(
    page: Page, field_name: str, on_cursor: CursorCallback | None = None
) -> Locator:
    await _close_any_open_modals(page, on_cursor=on_cursor)
    container = page.locator(f'.field[data-name="{field_name}"]').first
    btn = container.locator('button[data-action="selectLink"]').first
    await _point_at(btn, on_cursor)
    await btn.click()
    modal = page.locator(".modal.in, .modal.show").last
    await modal.wait_for(state="visible", timeout=8000)
    await modal.locator("table tbody tr").first.wait_for(
        state="visible", timeout=5000
    )
    return modal


async def _search_modal(
    page: Page,
    modal: Locator,
    query: str,
    on_cursor: CursorCallback | None = None,
) -> None:
    search_input = modal.locator('input[data-name="textFilter"]').first
    await _point_at(search_input, on_cursor)
    await search_input.fill(query)
    search_btn = modal.locator('button[data-action="search"]').first
    await _point_at(search_btn, on_cursor)
    await search_btn.click()
    await page.wait_for_timeout(600)


async def _find_row_index(
    modal: Locator, query: str
) -> tuple[int | None, list[str], str]:
    links = modal.locator("table tbody tr a.link")
    count = await links.count()
    if count == 0:
        return None, [], "no_match"

    candidates = [
        (await links.nth(i).inner_text()).strip() for i in range(min(count, 10))
    ]
    exact = [i for i, text in enumerate(candidates) if text.lower() == query.lower()]
    if len(exact) == 1:
        return exact[0], candidates, "ok"
    if count == 1:
        return 0, candidates, "ok"
    return None, candidates, "multiple_matches"


async def _select_single_from_modal(
    page: Page,
    field_name: str,
    query: str,
    on_cursor: CursorCallback | None = None,
) -> dict[str, Any]:
    modal = await _open_picker_modal(page, field_name, on_cursor=on_cursor)
    await _search_modal(page, modal, query, on_cursor=on_cursor)
    index, candidates, status = await _find_row_index(modal, query)
    if index is None:
        await _close_modal(modal, on_cursor=on_cursor)
        return {
            "selected": None,
            "reason": status,
            "query": query,
            "candidates": candidates,
        }

    chosen = candidates[index]
    link = modal.locator("table tbody tr a.link").nth(index)
    await _point_at(link, on_cursor)
    await link.click()
    await modal.wait_for(state="hidden", timeout=5000)
    return {"selected": chosen}


def _is_meeting_form(url: str) -> bool:
    return "#Meeting/create" in url or "#Meeting/edit/" in url


async def _select_multi_from_modal(
    page: Page,
    field_name: str,
    queries: list[str],
    on_cursor: CursorCallback | None = None,
) -> dict[str, Any]:
    selected: list[str] = []
    unresolved: list[dict[str, Any]] = []

    for query in queries:
        modal = await _open_picker_modal(page, field_name, on_cursor=on_cursor)
        await _search_modal(page, modal, query, on_cursor=on_cursor)
        index, candidates, status = await _find_row_index(modal, query)
        if index is None:
            await _close_modal(modal, on_cursor=on_cursor)
            unresolved.append(
                {"query": query, "reason": status, "candidates": candidates}
            )
            continue

        row = modal.locator("table tbody tr").nth(index)
        checkbox = row.locator("input.record-checkbox").first
        await _point_at(checkbox, on_cursor)
        await checkbox.check()
        select_btn = modal.locator('button[data-name="select"]').first
        await _point_at(select_btn, on_cursor)
        await select_btn.click()
        await modal.wait_for(state="hidden", timeout=5000)
        selected.append(candidates[index])

    return {"selected": selected, "unresolved": unresolved}


async def _remove_linked_items(
    page: Page,
    field_name: str,
    names: list[str],
    on_cursor: CursorCallback | None = None,
) -> list[dict[str, Any]]:
    container = page.locator(f'.field[data-name="{field_name}"]').first
    results: list[dict[str, Any]] = []

    for name in names:
        rows = container.locator(".link-container .list-group-item")
        removed = False
        for i in range(await rows.count()):
            row = rows.nth(i)
            name_el = row.locator(".link-item-name, span.text").first
            row_text = (await name_el.inner_text()).strip().lower() if await name_el.count() else ""
            if name.lower() not in row_text:
                continue
            remove_btn = row.locator('a[data-action="clearLink"]').first
            if await remove_btn.count() == 0:
                continue
            await _point_at(remove_btn, on_cursor)
            await remove_btn.click()
            results.append({"removed": name})
            removed = True
            break
        if not removed:
            results.append({"removed": None, "reason": "not_found", "name": name})

    return results


async def _set_attendee_status(
    page: Page,
    entity_type: str,
    name: str,
    status_value: str,
    on_cursor: CursorCallback | None = None,
) -> dict[str, Any]:
    field_map = {"user": "users", "users": "users", "contact": "contacts", "contacts": "contacts", "lead": "leads", "leads": "leads"}
    field_name = field_map.get(entity_type.strip().lower())
    if not field_name:
        return {"error": f"Unknown attendee type '{entity_type}'"}

    container = page.locator(f'.field[data-name="{field_name}"]').first
    rows = container.locator(".link-container .list-group-item")
    for i in range(await rows.count()):
        row = rows.nth(i)
        name_el = row.locator(".link-item-name").first
        row_text = (await name_el.inner_text()).strip().lower() if await name_el.count() else ""
        if name.lower() not in row_text:
            continue
        control = row.locator(".selectize-control").first
        if await control.count() == 0:
            continue
        inp = control.locator(".selectize-input").first
        await _point_at(inp, on_cursor)
        await inp.click()
        opt = control.locator(".option").filter(has_text=status_value).first
        if await opt.count() > 0:
            await _point_at(opt, on_cursor)
            await opt.click()
            return {"name": name, "status": status_value}
        await page.keyboard.press("Escape")
        return {"error": f"Status '{status_value}' not found"}

    return {"error": f"Attendee '{name}' not found under {field_name}"}


async def _set_selectize_field(
    page: Page,
    container_selector: str,
    value: str,
    on_cursor: CursorCallback | None = None,
) -> dict[str, Any]:
    control = page.locator(container_selector).first
    inp = control.locator(".selectize-input").first
    await _point_at(inp, on_cursor)
    await inp.click()
    dropdown = control.locator(".selectize-dropdown-content").first
    await dropdown.wait_for(state="visible", timeout=5000)

    options = dropdown.locator(".option")
    count = await options.count()
    available: list[str] = []

    for i in range(count):
        opt = options.nth(i)
        label = (await opt.inner_text()).strip()
        data_val = (await opt.get_attribute("data-value")) or ""
        available.append(label)
        if value.lower() in {label.lower(), data_val.lower()}:
            await _point_at(opt, on_cursor)
            await opt.click()
            return {"selected": label}

    await page.keyboard.press("Escape")
    return {
        "selected": None,
        "reason": "option_not_found",
        "requested": value,
        "available_options": available,
    }


async def _get_selectize_label(page: Page, container_selector: str) -> str:
    item = page.locator(f"{container_selector} .selectize-input .item").first
    if await item.count() == 0:
        return ""
    return (await item.inner_text()).strip()


async def _set_date_field(
    page: Page,
    selector: str,
    value: str,
    on_cursor: CursorCallback | None = None,
) -> None:
    locator = page.locator(selector).first
    await _point_at(locator, on_cursor)
    await locator.evaluate(
        """(el, val) => {
            const $ = window.$;
            $(el).datepicker('update', val);
            $(el).trigger('changeDate');
            $(el).trigger('change');
            $(el).datepicker('hide');
            el.blur();
        }""",
        value,
    )
    await page.locator(".page-header, .header-title").first.click()


async def _set_time_field(
    page: Page,
    selector: str,
    value: str,
    on_cursor: CursorCallback | None = None,
) -> None:
    locator = page.locator(selector).first
    await _point_at(locator, on_cursor)
    await locator.evaluate(
        """(el, val) => {
            const $ = window.$;
            el.value = val;
            if ($ && $(el).timepicker) {
                $(el).timepicker('hide');
            }
            el.dispatchEvent(new Event('input', { bubbles: true }));
            el.dispatchEvent(new Event('change', { bubbles: true }));
            el.blur();
        }""",
        value,
    )
    await page.locator(".page-header, .header-title").first.click()


async def _set_text_field(
    page: Page,
    selector: str,
    value: str,
    on_cursor: CursorCallback | None = None,
) -> None:
    locator = page.locator(selector).first
    await _point_at(locator, on_cursor)
    await locator.click()
    await locator.fill(value)
    await locator.dispatch_event("change")
    await locator.press("Tab")


async def _add_reminder(
    page: Page,
    reminder_type: str | None,
    timing: str | None,
    on_cursor: CursorCallback | None = None,
) -> dict[str, Any]:
    add_btn = page.locator(
        '.field[data-name="reminders"] button[data-action="addReminder"]'
    ).first
    await _point_at(add_btn, on_cursor)
    await add_btn.click()
    await page.wait_for_timeout(250)

    row_controls = (
        page.locator('.field[data-name="reminders"] .reminder')
        .last.locator(".selectize-control")
    )
    result: dict[str, Any] = {}
    if reminder_type and await row_controls.count() >= 1:
        inp = row_controls.nth(0).locator(".selectize-input")
        await _point_at(inp, on_cursor)
        await inp.click()
        opt = row_controls.nth(0).locator(".option").filter(has_text=reminder_type).first
        if await opt.count() > 0:
            await _point_at(opt, on_cursor)
            await opt.click()
            result["type"] = reminder_type
        else:
            await page.keyboard.press("Escape")

    if timing and await row_controls.count() >= 2:
        inp = row_controls.nth(1).locator(".selectize-input")
        await _point_at(inp, on_cursor)
        await inp.click()
        opt = row_controls.nth(1).locator(".option").filter(has_text=timing).first
        if await opt.count() > 0:
            await _point_at(opt, on_cursor)
            await opt.click()
            result["timing"] = timing
        else:
            await page.keyboard.press("Escape")

    return result


async def list_records(
    page: Page,
    entity: str,
    query: str = "",
    keep_open: bool = True,
    on_cursor: CursorCallback | None = None,
) -> dict[str, Any]:
    key = entity.strip().lower()
    if not _is_meeting_form(page.url):
        return await navigate_to(page, key, on_cursor=on_cursor)

    if key in LIST_PICKER_MAP:
        field_name = LIST_PICKER_MAP[key]
    elif key in {"accounts", "opportunities", "cases"}:
        type_map = {
            "accounts": "Account",
            "opportunities": "Opportunity",
            "cases": "Case",
        }
        await _set_selectize_field(
            page,
            SELECTIZE_FIELDS["parent_type"],
            type_map[key],
            on_cursor=on_cursor,
        )
        field_name = "parent"
    else:
        return {
            "error": f"Cannot inspect '{entity}' without leaving the form.",
            "supported": [
                "users",
                "contacts",
                "leads",
                "teams",
                "accounts",
                "opportunities",
                "cases",
            ],
        }

    modal = await _open_picker_modal(page, field_name, on_cursor=on_cursor)
    if query:
        await _search_modal(page, modal, query, on_cursor=on_cursor)

    links = modal.locator("table tbody tr a.link")
    count = await links.count()
    items = [(await links.nth(i).inner_text()).strip() for i in range(min(count, 10))]
    if not keep_open:
        await _close_modal(modal, on_cursor=on_cursor)
    return {
        "entity": key,
        "query": query,
        "count": count,
        "items": items,
        "modal_open": keep_open,
    }


async def navigate_to(
    page: Page,
    section: str,
    discard_unsaved: bool = False,
    on_cursor: CursorCallback | None = None,
) -> dict[str, Any]:
    key = section.strip().lower()
    if key not in SECTIONS:
        return {"error": f"Unknown section '{section}'", "valid": list(SECTIONS)}
    nav = await _wait_for_hash(
        page, SECTIONS[key], discard_unsaved=discard_unsaved, on_cursor=on_cursor
    )
    if not nav["navigated"]:
        return {
            **nav,
            "message": "There is an unsaved form open. Use list_records to look up records without leaving, or ask the user before discarding unsaved changes.",
            "url": page.url,
        }
    return await read_screen(page)


async def read_screen(page: Page) -> dict[str, Any]:
    heading_el = page.locator(".header-title").first
    heading = (await heading_el.inner_text()).strip() if await heading_el.count() else ""
    body_text = await page.locator("#main").inner_text()
    return {
        "url": page.url,
        "heading": heading,
        "visible_text": body_text[:600].strip(),
    }


async def edit_meeting(
    page: Page, on_cursor: CursorCallback | None = None
) -> dict[str, Any]:
    await _close_any_open_modals(page, on_cursor=on_cursor)
    if _is_meeting_form(page.url):
        return await get_meeting_form_state(page)
    if "#Meeting/view/" not in page.url:
        return {
            "error": "Not currently viewing a saved Meeting record.",
            "url": page.url,
        }
    edit_btn = page.locator('button[data-action="edit"]').first
    await _point_at(edit_btn, on_cursor)
    await edit_btn.click()
    await page.locator(TEXT_FIELDS["name"]).first.wait_for(
        state="visible", timeout=10000
    )
    return await get_meeting_form_state(page)


async def open_create_meeting(
    page: Page, on_cursor: CursorCallback | None = None
) -> dict[str, Any]:
    await _close_any_open_modals(page, on_cursor=on_cursor)
    await _wait_for_hash(
        page, "#Meeting/create", discard_unsaved=True, on_cursor=on_cursor
    )
    await page.locator(TEXT_FIELDS["name"]).first.wait_for(
        state="visible", timeout=10000
    )
    return await get_meeting_form_state(page)


async def update_meeting_fields(
    page: Page,
    fields: dict[str, Any],
    on_cursor: CursorCallback | None = None,
) -> dict[str, Any]:
    await _close_any_open_modals(page, on_cursor=on_cursor)
    results: dict[str, Any] = {}

    if fields.get("parent_type"):
        results["parent_type"] = await _set_selectize_field(
            page,
            SELECTIZE_FIELDS["parent_type"],
            str(fields["parent_type"]),
            on_cursor=on_cursor,
        )

    if fields.get("clear_parent"):
        clear_btn = page.locator(
            '.field[data-name="parent"] button[data-action="clearLink"]'
        ).first
        if await clear_btn.is_visible():
            await _point_at(clear_btn, on_cursor)
            await clear_btn.click()
        results["parent"] = "cleared"

    if fields.get("status"):
        results["status"] = await _set_selectize_field(
            page,
            SELECTIZE_FIELDS["status"],
            str(fields["status"]),
            on_cursor=on_cursor,
        )

    if "date_start" in fields and fields["date_start"] is not None:
        await _set_date_field(
            page, TEXT_FIELDS["date_start"], str(fields["date_start"]), on_cursor
        )
        results["date_start"] = fields["date_start"]

    if "time_start" in fields and fields["time_start"] is not None:
        await _set_time_field(
            page, TEXT_FIELDS["time_start"], str(fields["time_start"]), on_cursor
        )
        results["time_start"] = fields["time_start"]

    if fields.get("date_start") or fields.get("time_start"):
        await page.wait_for_timeout(150)

    if fields.get("duration"):
        results["duration"] = await _set_selectize_field(
            page,
            SELECTIZE_FIELDS["duration"],
            str(fields["duration"]),
            on_cursor=on_cursor,
        )
        await page.wait_for_timeout(150)

    if "date_end" in fields and fields["date_end"] is not None:
        await _set_date_field(
            page, TEXT_FIELDS["date_end"], str(fields["date_end"]), on_cursor
        )
        results["date_end"] = fields["date_end"]

    if "time_end" in fields and fields["time_end"] is not None:
        await _set_time_field(
            page, TEXT_FIELDS["time_end"], str(fields["time_end"]), on_cursor
        )
        results["time_end"] = fields["time_end"]

    for key in ("name", "description"):
        if key in fields and fields[key] is not None:
            await _set_text_field(
                page, TEXT_FIELDS[key], str(fields[key]), on_cursor
            )
            results[key] = fields[key]

    if fields.get("clear_reminders"):
        remove_btns = page.locator(
            '.field[data-name="reminders"] button[data-action="removeReminder"]'
        )
        while await remove_btns.count() > 0:
            await _point_at(remove_btns.first, on_cursor)
            await remove_btns.first.click()
        results["reminders"] = "cleared"

    if fields.get("add_reminder"):
        rem = fields["add_reminder"]
        if isinstance(rem, dict):
            results["add_reminder"] = await _add_reminder(
                page, rem.get("type"), rem.get("timing"), on_cursor=on_cursor
            )

    for key, (field_name, _) in SINGLE_PICKERS.items():
        if key not in fields or not fields[key]:
            continue
        results[key] = await _select_single_from_modal(
            page, field_name, str(fields[key]), on_cursor=on_cursor
        )

    for key, field_name in MULTI_PICKERS.items():
        if key not in fields or not fields[key]:
            continue
        names = (
            [str(n) for n in fields[key]]
            if isinstance(fields[key], list)
            else [str(fields[key])]
        )
        results[key] = await _select_multi_from_modal(
            page, field_name, names, on_cursor=on_cursor
        )

    for key, field_name in REMOVE_MULTI_PICKERS.items():
        if key not in fields or not fields[key]:
            continue
        names = (
            [str(n) for n in fields[key]]
            if isinstance(fields[key], list)
            else [str(fields[key])]
        )
        results[key] = await _remove_linked_items(
            page, field_name, names, on_cursor=on_cursor
        )

    if fields.get("attendee_status"):
        item = fields["attendee_status"]
        if isinstance(item, dict):
            results["attendee_status"] = await _set_attendee_status(
                page,
                str(item.get("type", "")),
                str(item.get("name", "")),
                str(item.get("status", "")),
                on_cursor=on_cursor,
            )

    state = await get_meeting_form_state(page)
    return {"updates": results, "form_state": state}


async def get_meeting_form_state(page: Page) -> dict[str, Any]:
    state: dict[str, Any] = {"url": page.url}

    for key, selector in TEXT_FIELDS.items():
        el = page.locator(selector).first
        if await el.count() > 0:
            state[key] = await el.input_value()

    for key, selector in SELECTIZE_FIELDS.items():
        state[key] = await _get_selectize_label(page, selector)

    for key, (_, input_selector) in SINGLE_PICKERS.items():
        el = page.locator(input_selector).first
        if await el.count() > 0:
            state[key] = await el.input_value()

    for key, field_name in MULTI_PICKERS.items():
        container = page.locator(f'.field[data-name="{field_name}"]').first
        if await container.count() == 0:
            state[key] = []
            continue
        state[key] = await container.evaluate(
            """(el) => {
                const names = [];
                const rows = el.querySelectorAll('.link-container .list-group-item');
                for (const row of rows) {
                    const nameEl = row.querySelector('.link-item-name, span.text');
                    const text = (nameEl ? nameEl.textContent : '')
                        .replace(/\\u00a0/g, ' ')
                        .trim();
                    if (text) names.push(text);
                }
                return names;
            }"""
        )

    rem_count = await page.locator(
        '.field[data-name="reminders"] .reminder'
    ).count()
    state["reminders_count"] = rem_count

    errors: list[str] = []
    popovers = page.locator(".popover-content, .alert-danger")
    for i in range(await popovers.count()):
        text = (await popovers.nth(i).inner_text()).strip()
        if text:
            errors.append(text)
    if errors:
        state["errors"] = errors

    return state


async def save_meeting(
    page: Page, on_cursor: CursorCallback | None = None
) -> dict[str, Any]:
    await _close_any_open_modals(page, on_cursor=on_cursor)
    save_btn = page.locator('button[data-action="save"]').first
    await _point_at(save_btn, on_cursor)
    await save_btn.click()
    await page.wait_for_timeout(1200)

    if "#Meeting/view/" in page.url:
        return {"saved": True, "url": page.url, "screen": await read_screen(page)}

    return {
        "saved": False,
        "url": page.url,
        "form_state": await get_meeting_form_state(page),
    }


async def cancel_meeting(
    page: Page, on_cursor: CursorCallback | None = None
) -> dict[str, Any]:
    await _close_any_open_modals(page, on_cursor=on_cursor)
    cancel_btn = page.locator('button[data-action="cancel"]').first
    await _point_at(cancel_btn, on_cursor)
    await cancel_btn.click()
    await page.wait_for_timeout(450)
    await _dismiss_leave_modal(page, accept=True, on_cursor=on_cursor)
    await page.wait_for_timeout(300)
    return {"cancelled": True, "screen": await read_screen(page)}


async def run_tool(
    page: Page,
    name: str,
    args: dict[str, Any],
    on_cursor: CursorCallback | None = None,
) -> dict[str, Any]:
    if name == "navigate_to":
        return await navigate_to(
            page,
            str(args.get("section", "")),
            discard_unsaved=bool(args.get("discard_unsaved", False)),
            on_cursor=on_cursor,
        )
    if name == "read_screen":
        return await read_screen(page)
    if name == "list_records":
        return await list_records(
            page,
            str(args.get("entity", "")),
            str(args.get("query", "")),
            keep_open=bool(args.get("keep_open", True)),
            on_cursor=on_cursor,
        )
    if name == "close_modal":
        await _close_any_open_modals(page, on_cursor=on_cursor)
        return {"closed": True, "form_state": await get_meeting_form_state(page)}
    if name == "open_create_meeting":
        return await open_create_meeting(page, on_cursor=on_cursor)
    if name == "edit_meeting":
        return await edit_meeting(page, on_cursor=on_cursor)
    if name == "update_meeting_fields":
        return await update_meeting_fields(page, args, on_cursor=on_cursor)
    if name == "get_meeting_form_state":
        return await get_meeting_form_state(page)
    if name == "save_meeting":
        return await save_meeting(page, on_cursor=on_cursor)
    if name == "cancel_meeting":
        return await cancel_meeting(page, on_cursor=on_cursor)
    return {"error": f"Unknown tool '{name}'"}
