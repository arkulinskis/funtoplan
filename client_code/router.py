"""Page addresses: #name/arg -> a page Form (open_form), with sign-in and family-board rules.

    PAGES[name] = (who may open it, browser-tab title)
        who: None = anyone, "guest" = signed out only, "user" = signed in (no board needed), "family" = on a board
    NAV = the main menu (desktop rail + phone tab bar): (page, label, icon)
Invite links keep the JavaScript version's address: #join=ABC123 (the QR code holds it). The code is remembered
(ftp.S["pending_join"]) and the visitor lands on the landing page, the start page or their board.
"""
import re

import anvil
import anvil.js
from anvil.js import window

from . import ftp, state

PAGES = {
    "landing": (None, "A family chore board with brownie points"),
    "auth": ("guest", "Log in"),
    "start": ("user", "Start or join a family board"),
    "home": ("family", "Today"),
    "board": ("family", "Board"),
    "chat": ("family", "Family chat"),
    "family": ("family", "Family"),
    "week": ("family", "This week"),
    "letter": ("family", "School letter"),
    "leave": ("family", "Leaving the house"),
    "kids": ("family", "Kids' view"),
    "meeting": ("family", "Sunday meeting"),
    "homes": ("family", "Two homes"),
    "privacy": ("family", "Child privacy"),
    "birthday": ("family", "Birthdays"),
    "babysitter": ("family", "Babysitter"),
    "kitchen": ("family", "Kitchen tablet"),
    # pages behind a secret link, no account: the server checks the token (home_api.ftp_guest)
    "sitter": (None, "For the babysitter"),
    "gifts": (None, "Gift list"),
    "tablet": (None, "Kitchen"),
}
GUEST_PAGES = ("sitter", "gifts", "tablet")
FULL_PAGES = ("kids", "tablet")  # no menu, no footer
# what the drawer on Today and the Family page offers: (page, emoji, title, line under it)
TOOLS = [("letter", "✉️", "School letter", "Photo in, dates out"), ("leave", "🎒", "Door list", "What each child needs today"),
         ("kids", "🦖", "Kids' view", "Pictures and one big button"), ("meeting", "☕", "Sunday meeting", "Plan the week in ten minutes"),
         ("babysitter", "🌙", "Babysitter", "A page that ends at midnight"), ("birthday", "🎂", "Birthdays", "Guests and secret gifts"),
         ("homes", "🏠", "Two homes", "Which week, what to pack"), ("kitchen", "📺", "Kitchen tablet", "The fridge door, always on"),
         ("privacy", "🔒", "Child privacy", "What is kept, and until when")]
# #week (and #week/YYYY-MM-DD) isn't in NAV, so the phone tab bar stays 2 + the red magnet + 2: Board and Home link to it.
NAV = [("home", "Home", "home"), ("board", "Board", "board"), ("chat", "Chat", "chat"), ("family", "Family", "family")]
APP_NAME = "Fun To Plan"
_r: dict = {"after": "", "listening": False, "page": ""}


def _form(name):
    """The page's Form class (imported when first needed, so start-up stays quick)."""
    if name == "landing":
        from .Pages.Landing import Landing
        return Landing
    if name == "auth":
        from .Pages.Auth import Auth
        return Auth
    if name == "start":
        from .Pages.Start import Start
        return Start
    if name == "board":
        from .Pages.Board import Board
        return Board
    if name == "chat":
        from .Pages.Chat import Chat
        return Chat
    if name == "family":
        from .Pages.Family import Family
        return Family
    if name == "week":
        from .Pages.Week import Week
        return Week
    if name == "letter":
        from .Pages.Letter import Letter
        return Letter
    if name == "leave":
        from .Pages.Leave import Leave
        return Leave
    if name == "kids":
        from .Pages.Kids import Kids
        return Kids
    if name == "meeting":
        from .Pages.Meeting import Meeting
        return Meeting
    if name == "homes":
        from .Pages.Homes import Homes
        return Homes
    if name == "privacy":
        from .Pages.Privacy import Privacy
        return Privacy
    if name == "birthday":
        from .Pages.Birthday import Birthday
        return Birthday
    if name == "babysitter":
        from .Pages.Babysitter import Babysitter
        return Babysitter
    if name == "kitchen":
        from .Pages.Kitchen import Kitchen
        return Kitchen
    if name == "sitter":
        from .Pages.SitterGuest import SitterGuest
        return SitterGuest
    if name == "gifts":
        from .Pages.GiftsGuest import GiftsGuest
        return GiftsGuest
    if name == "tablet":
        from .Pages.Tablet import Tablet
        return Tablet
    from .Pages.Home import Home
    return Home


def _held():
    """This device is a kitchen tablet or in a child's hands: every address leads back there until a grown-up leaves."""
    token = state.store_get("tablet")
    if token:
        return "tablet", [str(token)]
    kid = state.store_get("kids")
    if kid and ftp.st():
        return "kids", [str(kid)]
    return None


def _hide_from_search(on):
    doc = window.document
    old = doc.getElementById("ftp-noindex")
    if on and not old:
        m = doc.createElement("meta")
        m.id = "ftp-noindex"
        m.setAttribute("name", "robots")
        m.setAttribute("content", "noindex, nofollow")
        ftp.loose(doc.head).appendChild(m)
    elif old and not on:
        old.remove()


def parse(hash_text):
    h = (hash_text or "").lstrip("#").lstrip("!").lstrip("/").split("?")[0]
    parts = [window.decodeURIComponent(p) for p in h.split("/") if p]
    return (parts[0] if parts else ""), parts[1:]


def href(name, *args):
    return "#" + "/".join([name] + [window.encodeURIComponent(str(a)) for a in args if a not in (None, "")])


def home_page():
    if ftp.st():
        return "home"
    return "start" if state.me() else "landing"


def current():
    return _r["page"]


def show():
    """Open the page for the current address."""
    name, args = parse(window.location.hash)
    m = re.match(r"^join=([A-Za-z0-9]{6})$", name)
    if m:  # an invite link or QR code
        ftp.S["pending_join"] = m.group(1).upper()
        name, args = home_page(), []
        if name == "home":
            if ftp.st()["family"]["code"] != ftp.S["pending_join"]:
                state.toast("You are already on a family board. Leave it first to join another one.")
            ftp.S["pending_join"] = None
        window.history.replaceState(None, "", href(name))
    if name not in PAGES:
        name, args = home_page(), []
    held = _held()
    if held and (name != held[0] or args[:1] != held[1]):
        name, args = held
        window.history.replaceState(None, "", href(name, *args))
    _hide_from_search(name in GUEST_PAGES)
    who = PAGES[name][0]
    moved = False
    if who == "guest" and state.me():
        name, args, moved = home_page(), [], True
    elif who in ("user", "family") and not state.me():
        _r["after"] = window.location.hash  # the address stays: back there after logging in
        name, args = "auth", []
    elif who == "family" and not ftp.st():
        name, args, moved = "start", [], True
    elif name == "start" and ftp.st():
        name, args, moved = "home", [], True
    if moved:
        window.history.replaceState(None, "", href(name))
    window.document.title = PAGES[name][1] + " · " + APP_NAME
    ftp.loose(window.document.body).classList.toggle("hm-full", name in FULL_PAGES)
    window.UI_READY = False
    _r["page"] = name
    page = _form(name)(args=args)
    anvil.open_form(page)
    shell = getattr(page, "layout", None)
    if shell is not None and hasattr(shell, "refresh"):
        shell.refresh(name)  # Anvil reuses the layout between pages: tell it who is signed in and which page is open
    if not getattr(page, "keeps_scroll", False):
        window.scrollTo(0, 0)
    window.UI_READY = True  # tests and screenshots wait for this


def go(name, *args):
    """Go to a page. Same address again = reload the page."""
    target = href(name, *args)
    if window.location.hash == target:
        show()
    else:
        window.location.hash = target


def replace(name, *args):
    """Change the address without opening anything (a page that switches its own view)."""
    window.history.replaceState(None, "", href(name, *args))


def after_sign_in():
    """Once signed in: the page they were heading for, or their board (or the start page without one)."""
    target = _r["after"]
    _r["after"] = ""
    if target and target != window.location.hash:
        window.location.hash = target
    else:
        go(home_page())


def _on_hash(event):
    show()


def start():
    if not _r["listening"]:
        window.addEventListener("hashchange", anvil.js.report_exceptions(_on_hash))
        _r["listening"] = True
    show()
