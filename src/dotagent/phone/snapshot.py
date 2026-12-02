"""Pure reading of the phone's screen (item 2334): WebDriverAgent's XML source into elements with refs, and the lines of
them the model reads.

Everything a screen shows comes from the apps on the phone and the people who write to the owner, so the lines only
appear inside the ``<screen_content>`` fence of :func:`dotagent.desktop.render.fence_screen`; the header carries what
Dot itself knows. A secure text field never shows its value.
"""

import xml.etree.ElementTree as ET
from collections.abc import Sequence

from dotagent.core.errors import PhoneError, ToolInputError
from dotagent.desktop.render import fence_screen
from dotagent.phone.types import KEY_KIND, REF_PREFIX, PhoneElement, PhoneKeyboard, PhoneScreen, PhoneStep

_TYPE_PREFIX: str = "XCUIElementType"
_APPLICATION: str = "Application"
_KEYBOARD: str = "Keyboard"
_SECURE_FIELD: str = "SecureTextField"
# What a screen holds that is of no use without a label: the layout around it.
_LAYOUT: frozenset[str] = frozenset(
    {"Window", "Other", "ScrollView", "Table", "CollectionView", "Group", "Application", "Keyboard", "Key", "Alert"}
)
# The elements whose words are the screen's titles: a navigation bar's, an alert's, a web view's (a page's title), and
# the address a browser shows (Safari's field is named URL, Chrome's and others' Address).
_TITLE_KINDS: frozenset[str] = frozenset({"NavigationBar", "Alert", "WebView"})
_ADDRESS_NAMES: frozenset[str] = frozenset({"url", "address", "addressbar", "tabbaritemtitle"})
_LABEL_CHARS: int = 100
_VALUE_CHARS: int = 80
_SOURCE_CHARS: int = 400


def _int(node: ET.Element, attribute: str) -> int:
    """A number of ``node``'s geometry: 0 when WebDriverAgent leaves it out, a :class:`PhoneError` when it is not a
    number, as a tap on a wrong place would follow from it."""
    raw: str | None = node.get(attribute)
    if raw is None:
        return 0
    try:
        return int(float(raw))
    except ValueError as error:
        raise PhoneError(
            "the phone's screen source has a value that is not a number",
            {"element": node.tag, "attribute": attribute, "value": raw[:_LABEL_CHARS]},
        ) from error


def _kind_of(tag: str) -> str:
    return tag.removeprefix(_TYPE_PREFIX)


def _element(node: ET.Element, ref: int) -> PhoneElement | None:
    """The element ``node`` is on the screen, or ``None`` when it is invisible, empty or only layout."""
    kind: str = _kind_of(node.tag)
    if node.get("visible") == "false":
        return None
    label: str = node.get("label") or ""
    name: str = node.get("name") or ""
    secure: bool = kind == _SECURE_FIELD
    value: str | None = None if secure else (node.get("value") or None)
    if kind in _LAYOUT and not (label or name):
        return None
    if not (label or name or value or kind not in _LAYOUT or secure):
        return None
    width: int = _int(node, "width")
    height: int = _int(node, "height")
    if width <= 0 or height <= 0:
        return None
    return PhoneElement(
        ref=ref,
        kind=kind,
        label=label,
        name=name,
        value=value,
        x=_int(node, "x"),
        y=_int(node, "y"),
        width=width,
        height=height,
        enabled=node.get("enabled") != "false",
        focused=node.get("focused") == "true",
        secure=secure,
    )


def parse_source(source: str, app_bundle: str | None) -> PhoneScreen:
    """The screen WebDriverAgent's XML ``source`` describes. ``app_bundle`` is the bundle id of the application in
    front, which the source does not carry. Raises :class:`PhoneError` for text that is no XML."""
    try:
        root: ET.Element = ET.fromstring(source)
    except ET.ParseError as error:
        raise PhoneError(
            "the phone's screen source is not XML", {"error": str(error), "head": source[:_SOURCE_CHARS]}
        ) from error
    application: ET.Element = next((node for node in root.iter() if _kind_of(node.tag) == _APPLICATION), root)
    elements: list[PhoneElement] = []
    keyboards: list[PhoneKeyboard] = []
    titles: list[str] = []

    def walk(node: ET.Element) -> None:
        titles.extend(_titles_of(node))
        if _kind_of(node.tag) == _KEYBOARD:
            if node.get("visible") != "false":
                keyboards.append(_keyboard(node))
            return
        found: PhoneElement | None = _element(node, len(elements) + 1) if node is not application else None
        if found is not None:
            elements.append(found)
        for child in node:
            walk(child)

    walk(application)
    return PhoneScreen(
        app_name=application.get("name") or application.get("label") or "",
        app_bundle=app_bundle,
        width=_int(application, "width"),
        height=_int(application, "height"),
        keyboard=keyboards[0] if keyboards else None,
        elements=tuple(elements),
        titles=tuple(dict.fromkeys(titles)),
    )


def _titles_of(node: ET.Element) -> list[str]:
    """The titles ``node`` gives the screen: the words of a navigation bar, an alert or a web view, and the address a
    browser's address field shows, visible or not (a title is read to refuse, so one hidden counts too)."""
    kind: str = _kind_of(node.tag)
    name: str = node.get("name") or ""
    if kind in _TITLE_KINDS:
        return [part for part in (node.get("label"), name) if part]
    if name.replace(" ", "").casefold() in _ADDRESS_NAMES:
        return [part for part in (node.get("value"), node.get("label")) if part]
    return []


def _keyboard(node: ET.Element) -> PhoneKeyboard:
    """The keyboard ``node`` is: its area and its visible keys (every element with a label or a name in it, a key or a
    button such as Return), each of kind ``Key``."""
    keys: list[PhoneElement] = []
    for inner in node.iter():
        if inner is node or inner.get("visible") == "false":
            continue
        label: str = inner.get("label") or ""
        name: str = inner.get("name") or ""
        width: int = _int(inner, "width")
        height: int = _int(inner, "height")
        if not (label or name) or width <= 0 or height <= 0:
            continue
        keys.append(
            PhoneElement(
                ref=0,
                kind=KEY_KIND,
                label=label,
                name=name,
                value=None,
                x=_int(inner, "x"),
                y=_int(inner, "y"),
                width=width,
                height=height,
                enabled=inner.get("enabled") != "false",
                focused=False,
                secure=False,
            )
        )
    return PhoneKeyboard(
        x=_int(node, "x"), y=_int(node, "y"), width=_int(node, "width"), height=_int(node, "height"), keys=tuple(keys)
    )


def parse_ref(raw: str) -> int:
    """The number of a ref such as ``p12``."""
    text: str = raw.strip().lower()
    if not text.startswith(REF_PREFIX) or not text[len(REF_PREFIX) :].isdigit():
        raise ToolInputError(f"{raw!r} is not a ref of the phone's screen (p1, p2, …)", {"ref": raw})
    return int(text[len(REF_PREFIX) :])


def element_for_ref(screen: PhoneScreen, ref: int) -> PhoneElement:
    """The element numbered ``ref`` on ``screen``, else a :class:`ToolInputError` that says to look again."""
    for element in screen.elements:
        if element.ref == ref:
            return element
    raise ToolInputError(
        f"the screen has no element {REF_PREFIX}{ref}: take a new phone_snapshot and use its refs",
        {"ref": f"{REF_PREFIX}{ref}", "elements": len(screen.elements)},
    )


def point_target(screen: PhoneScreen, x: int, y: int) -> PhoneElement | None:
    """What a tap at the point lands on: a key of the keyboard when the point is on it (an unnamed key of kind ``Key``
    where no key holds the point, as it still presses one), else the smallest element of the screen there."""
    keyboard: PhoneKeyboard | None = screen.keyboard
    if keyboard is not None and keyboard.holds(x, y):
        key: PhoneElement | None = element_at(keyboard.keys, x, y)
        if key is not None:
            return key
        return PhoneElement(
            ref=0, kind=KEY_KIND, label="", name="", value=None, x=x, y=y, width=1, height=1, enabled=True,
            focused=False, secure=False,
        )  # fmt: skip
    return element_at(screen.elements, x, y)


def element_at(elements: Sequence[PhoneElement], x: int, y: int) -> PhoneElement | None:
    """The smallest element that holds the point, which a tap there lands on (the later one when two are as small)."""
    holding: list[PhoneElement] = [
        element
        for element in elements
        if element.x <= x < element.x + element.width and element.y <= y < element.y + element.height
    ]
    return min(reversed(holding), key=lambda element: element.width * element.height, default=None)


# The kinds of element a tap may land on inside the one it names as part of it, when they say what it says (item 2368).
_PART_KINDS: frozenset[str] = frozenset({"StaticText", "Image", "Icon"})


def middle_refusal(screen: PhoneScreen, element: PhoneElement) -> str | None:
    """Why a tap at the middle of ``element`` (one of ``screen``'s elements), where a step that names it by its ref
    taps, would not land on it, or ``None``: the middle is off the screen, under the keyboard (a cell half behind it
    whose middle is the send key), or on a smaller element that is not part of it: one outside it, or one inside it
    with words of its own (a button inside a row). The step is judged on the element it names, so it must land there
    (item 2368); a text inside a button that says what the button says is part of it."""
    x, y = element.center
    if screen.width > 0 and screen.height > 0 and not (0 <= x < screen.width and 0 <= y < screen.height):
        return "the middle of the element is off the screen: swipe it into view and take a new phone_snapshot"
    if screen.keyboard is not None and screen.keyboard.holds(x, y):
        return (
            "the middle of the element is under the keyboard, where a tap presses a key: swipe the element into view "
            "or close the keyboard, then take a new phone_snapshot"
        )
    landing: PhoneElement | None = element_at(screen.elements, x, y)
    if landing is None or landing.ref == element.ref:
        return None
    inside: bool = (
        element.x <= landing.x
        and landing.x + landing.width <= element.x + element.width
        and element.y <= landing.y
        and landing.y + landing.height <= element.y + element.height
    )
    # Only a plain text or picture saying exactly what the element says is part of it: a control inside a row whose
    # words hold its label ("Send" in a cell that reads "Mom, Send the photos", words another person wrote) is not.
    if inside and landing.kind in _PART_KINDS and landing.text != "" and landing.text == element.text:
        return None
    return (
        f"the middle of the element is on another one, {REF_PREFIX}{landing.ref} ({landing.kind}), where the tap would "
        f"land: name {REF_PREFIX}{landing.ref} if that is what to tap"
    )


def screen_digest(screen: PhoneScreen) -> tuple[str | None, tuple[tuple[str, str, str, str | None], ...]]:
    """What stays the same while nobody touches the screen: the app and each element's kind, words and value (the
    handover's idle test reads two of these some seconds apart)."""
    return screen.app_bundle, tuple((e.kind, e.label, e.name, e.value) for e in screen.elements)


def row_words(screen: PhoneScreen, element: PhoneElement) -> tuple[str, ...]:
    """The words of the other elements of ``screen`` on the row of ``element`` (one of its elements): those whose
    height spans its middle, as its cell and the texts beside it, in the screen's order. Their values are left out, as
    typing changes them."""
    middle: int = element.center[1]
    return tuple(
        other.text
        for other in screen.elements
        if other.ref != element.ref and other.text and other.y <= middle < other.y + other.height
    )


def same_element(
    first_screen: PhoneScreen, first: PhoneElement, second_screen: PhoneScreen, second: PhoneElement
) -> bool:
    """Whether ``first`` of ``first_screen`` and ``second`` of ``second_screen`` name the same control: the screen moved
    on when the element a ref named is not. Refs count the elements in the screen's order, so once a row came in above,
    a ref names the like-labelled button of another row (each mail's Delete): the words on the element's row must be
    the same too (item 2367). Where it is may change (the keyboard lifts a message's field and its Send button)."""
    return (first.kind, first.label, first.name, first.secure, row_words(first_screen, first)) == (
        second.kind,
        second.label,
        second.name,
        second.secure,
        row_words(second_screen, second),
    )


def _clip(text: str, limit: int) -> str:
    flat: str = " ".join(text.split())
    return flat if len(flat) <= limit else f"{flat[: limit - 1]}…"


def element_line(element: PhoneElement) -> str:
    """One line for ``element``: ref, kind, its words, its value, where it is and what is off about it."""
    words: str = _clip(element.label or element.name, _LABEL_CHARS)
    parts: list[str] = [f"{REF_PREFIX}{element.ref}", element.kind]
    if words:
        parts.append(f'"{words}"')
    if element.secure:
        parts.append("(secure field, value hidden)")
    elif element.value is not None and element.value != element.label:
        parts.append(f"value={_clip(element.value, _VALUE_CHARS)!r}")
    parts.append(f"@{element.x},{element.y} {element.width}x{element.height}")
    if not element.enabled:
        parts.append("disabled")
    if element.focused:
        parts.append("focused")
    return " ".join(parts)


def screen_lines(screen: PhoneScreen, max_chars: int) -> list[str]:
    """The lines of the screen's elements, cut once they pass ``max_chars`` (a last line says how many are left)."""
    lines: list[str] = []
    used: int = 0
    for element in screen.elements:
        line: str = element_line(element)
        if used + len(line) + 1 > max_chars:
            lines.append(f"… {len(screen.elements) - len(lines)} more elements; swipe or open one to see them")
            break
        lines.append(line)
        used += len(line) + 1
    return lines


def screen_header(screen: PhoneScreen) -> str:
    """What Dot itself knows of the screen, written outside the fence."""
    return (
        f"iPhone screen: {len(screen.elements)} elements, {screen.width}x{screen.height} points"
        + (", keyboard open" if screen.keyboard is not None else "")
        + f"; refs ({REF_PREFIX}1, …) stay valid until the screen changes."
    )


def screen_source(screen: PhoneScreen) -> str:
    return screen.app_name or screen.app_bundle or "iPhone"


def render_screen(screen: PhoneScreen, max_chars: int, nonce: str) -> str:
    """The screen as the model reads it: a header Dot wrote, then the fenced lines."""
    lines: list[str] = screen_lines(screen, max_chars)
    body: str = "\n".join(lines) if lines else "(nothing visible)"
    return "\n".join((screen_header(screen), fence_screen(screen_source(screen), body, nonce)))


def target_in(screen: PhoneScreen | None, step: PhoneStep) -> PhoneElement | None:
    """The element ``step`` lands on according to ``screen`` (the one the model last read): the one its ref names, the
    one under its point, or the focused one for typing with no ref. A ref with no screen read is a
    :class:`ToolInputError`."""
    if step.ref is not None:
        if screen is None:
            raise ToolInputError("take a phone_snapshot first: its refs are what steps name", {"ref": step.ref})
        return element_for_ref(screen, parse_ref(step.ref))
    if screen is None:
        return None
    if step.action == "tap" and step.x is not None and step.y is not None:
        return point_target(screen, step.x, step.y)
    return next((element for element in screen.elements if element.focused), None) if step.action == "type" else None
